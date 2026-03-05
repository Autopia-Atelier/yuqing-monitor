#!/usr/bin/env python3
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from threading import local
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.deepseek_client import DeepSeekClient, load_deepseek_config


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Analyze all comments sentiment for one XHS note raw jsonl.")
    p.add_argument("--note-id", required=True, help="Target note id")
    p.add_argument("--raw-jsonl", required=True, help="Raw jsonl from comment validation")
    p.add_argument("--output-dir", required=True, help="Output directory")
    p.add_argument("--workers", type=int, default=6, help="Parallel workers")
    p.add_argument("--retries", type=int, default=0, help="Retry per comment")
    return p.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_comments(raw_path: Path, note_id: str) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Optional[str]], Dict[str, int]]:
    comments: Dict[str, Dict[str, Any]] = {}
    parent_map: Dict[str, Optional[str]] = {}
    expected_sub: Dict[str, int] = {}

    for line in raw_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if str(row.get("note_id") or "").strip() != note_id:
            continue
        phase = str(row.get("phase") or "").strip()
        response = row.get("response", {})
        api_data = response.get("data", {}) if isinstance(response, dict) else {}
        data = api_data.get("data", {}) if isinstance(api_data, dict) else {}
        comment_list = data.get("comments", []) if isinstance(data, dict) else []
        if not isinstance(comment_list, list):
            continue

        if phase == "list":
            for c in comment_list:
                if not isinstance(c, dict):
                    continue
                cid = str(c.get("id") or "").strip()
                if not cid:
                    continue
                comments[cid] = {
                    "comment_id": cid,
                    "content": str(c.get("content") or "").strip(),
                    "like_count": int(c.get("like_count") or 0),
                }
                parent_map.setdefault(cid, None)
                expected_sub[cid] = int(c.get("sub_comment_count") or 0)

                for sc in (c.get("sub_comments") or []):
                    if not isinstance(sc, dict):
                        continue
                    sid = str(sc.get("id") or "").strip()
                    if not sid:
                        continue
                    target = sc.get("target_comment") if isinstance(sc.get("target_comment"), dict) else {}
                    pid = str(target.get("id") or cid).strip() or cid
                    prev = comments.get(sid, {})
                    text = str(sc.get("content") or "").strip()
                    if len(text) >= len(str(prev.get("content") or "")):
                        comments[sid] = {
                            "comment_id": sid,
                            "content": text,
                            "like_count": int(sc.get("like_count") or 0),
                        }
                    parent_map[sid] = pid

        if phase == "detail":
            top_id = str(row.get("comment_id") or "").strip()
            for c in comment_list:
                if not isinstance(c, dict):
                    continue
                cid = str(c.get("id") or "").strip()
                if not cid:
                    continue
                text = str(c.get("content") or "").strip()
                prev = comments.get(cid, {})
                if len(text) >= len(str(prev.get("content") or "")):
                    comments[cid] = {
                        "comment_id": cid,
                        "content": text,
                        "like_count": int(c.get("like_count") or 0),
                    }
                target = c.get("target_comment") if isinstance(c.get("target_comment"), dict) else {}
                pid = str(target.get("id") or top_id).strip() or top_id or None
                parent_map[cid] = pid

    return comments, parent_map, expected_sub


def _depth(cid: str, parent_map: Dict[str, Optional[str]]) -> int:
    d = 1
    cur = cid
    seen = {cid}
    while True:
        p = parent_map.get(cur)
        if not p:
            return d
        if p in seen:
            return d
        seen.add(p)
        cur = p
        d += 1


_thread_local = local()


def _get_client() -> DeepSeekClient:
    c = getattr(_thread_local, "client", None)
    if c is None:
        cfg = load_deepseek_config()
        c = DeepSeekClient(cfg)
        _thread_local.client = c
    return c


def _classify(text: str, retries: int) -> Dict[str, Any]:
    for i in range(retries + 1):
        try:
            resp = _get_client().classify_rhetoric(text) or {}
            label = str(resp.get("label") or "neutral").strip().lower()
            if label not in {"positive", "neutral", "negative"}:
                label = "neutral"
            return {
                "label": label,
                "score": float(resp.get("score") or 0.0),
                "reason": str(resp.get("reason") or ""),
                "stance": str(resp.get("stance") or "informational"),
            }
        except Exception as e:
            if i >= retries:
                return {
                    "label": "neutral",
                    "score": 0.0,
                    "reason": f"deepseek_error:{type(e).__name__}",
                    "stance": "informational",
                }
            time.sleep(1.0 * (i + 1))
    return {"label": "neutral", "score": 0.0, "reason": "", "stance": "informational"}


def main() -> int:
    args = parse_args()
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    note_id = args.note_id.strip()
    raw_path = Path(args.raw_jsonl).resolve()
    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    comments, parent_map, expected_sub = _extract_comments(raw_path, note_id=note_id)
    rows = []
    for cid, item in comments.items():
        rows.append(
            {
                "comment_id": cid,
                "comment_text": item.get("content", ""),
                "like_count": int(item.get("like_count") or 0),
                "parent_comment_id": parent_map.get(cid),
                "depth": _depth(cid, parent_map),
            }
        )

    def worker(row: Dict[str, Any]) -> Dict[str, Any]:
        text = str(row.get("comment_text") or "").strip()[:1200]
        cls = _classify(text, retries=max(0, args.retries))
        out = dict(row)
        out.update(
            {
                "sentiment_label": cls["label"],
                "sentiment_score": cls["score"],
                "reason": cls["reason"],
                "stance": cls["stance"],
            }
        )
        return out

    analyzed: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futures = [ex.submit(worker, r) for r in rows]
        for f in as_completed(futures):
            analyzed.append(f.result())

    analyzed.sort(key=lambda x: (x["depth"], x["comment_id"]))
    negatives = [r for r in analyzed if r.get("sentiment_label") == "negative"]
    negatives.sort(key=lambda x: (float(x.get("sentiment_score", 0)), int(x.get("like_count", 0))), reverse=True)

    raw_out = out_dir / f"note_{note_id}_comment_sentiment_{run_id}_raw.jsonl"
    with raw_out.open("w", encoding="utf-8") as f:
        for r in analyzed:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    summary = {
        "run_id": run_id,
        "note_id": note_id,
        "generated_at": _now_iso(),
        "total_comments": len(analyzed),
        "negative_comments": len(negatives),
        "l1_count": sum(1 for r in analyzed if int(r.get("depth") or 1) == 1),
        "l2_count": sum(1 for r in analyzed if int(r.get("depth") or 1) == 2),
        "l3plus_count": sum(1 for r in analyzed if int(r.get("depth") or 1) >= 3),
        "depth_distribution": {
            str(k): v
            for k, v in sorted(
                {d: sum(1 for r in analyzed if int(r.get("depth") or 1) == d) for d in set(int(r.get("depth") or 1) for r in analyzed)}.items()
            )
        },
        "workers": args.workers,
        "retries": args.retries,
        "source_raw_jsonl": str(raw_path),
    }
    summary_out = out_dir / f"note_{note_id}_comment_sentiment_{run_id}_summary.json"
    summary_out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    md_out = out_dir / f"note_{note_id}_comment_sentiment_{run_id}_report.md"
    lines = [
        "# 评论负面识别报告（全量）",
        "",
        f"- note_id: `{note_id}`",
        f"- run_id: `{run_id}`",
        f"- total_comments: {len(analyzed)}",
        f"- l1_count: {summary['l1_count']}",
        f"- l2_count: {summary['l2_count']}",
        f"- l3plus_count: {summary['l3plus_count']}",
        f"- negative_comments: {len(negatives)}",
        f"- depth_distribution: {summary['depth_distribution']}",
        "",
        "## 全量负面评论（不截断）",
    ]
    for i, r in enumerate(negatives, start=1):
        lines.append(
            f"{i}. `{r['comment_id']}` depth={r['depth']} score={float(r.get('sentiment_score',0)):.3f} "
            f"likes={int(r.get('like_count',0))} parent=`{r.get('parent_comment_id')}`"
        )
        lines.append(f"   - text: {str(r.get('comment_text') or '').replace(chr(10), ' ')[:400]}")
        if r.get("reason"):
            lines.append(f"   - reason: {str(r.get('reason'))[:220]}")
    md_out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"raw={raw_out}")
    print(f"summary={summary_out}")
    print(f"report={md_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
