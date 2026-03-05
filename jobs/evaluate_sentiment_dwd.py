#!/usr/bin/env python3
import argparse
import json
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from threading import local
from typing import Any, Dict, List, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.deepseek_client import DeepSeekClient, load_deepseek_config
from collector.path_manager import build_artifact_path, ensure_project_layout, now_run_id
from collector.run_index import append_run_record
from collector.storage import write_jsonl


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Evaluate sentiment on dwd_content + dwd_comment using DeepSeek.")
    p.add_argument("--project", required=True, help="Project name, e.g. evomap")
    p.add_argument("--platform", default="xiaohongshu", help="Platform name")
    p.add_argument("--db-path", default="", help="Optional sqlite db path")
    p.add_argument("--run-id", default="", help="Optional run_id override")
    p.add_argument("--content-limit", type=int, default=100, help="Max content rows")
    p.add_argument("--comment-limit", type=int, default=300, help="Max comment rows")
    p.add_argument("--retries", type=int, default=0, help="DeepSeek retry count per item")
    p.add_argument("--workers", type=int, default=1, help="Parallel worker count for DeepSeek calls")
    return p.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _fetch_content(conn: sqlite3.Connection, platform: str, limit: int) -> List[Dict[str, Any]]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT content_id, IFNULL(title,''), IFNULL(content_text,''), IFNULL(url,''), IFNULL(like_count,0), IFNULL(comment_count,0)
        FROM dwd_content
        WHERE platform = ?
        ORDER BY IFNULL(fetched_at, '') DESC
        LIMIT ?
        """,
        (platform, limit),
    )
    rows = []
    for r in cur.fetchall():
        rows.append(
            {
                "content_id": str(r[0] or ""),
                "title": str(r[1] or ""),
                "content_text": str(r[2] or ""),
                "url": str(r[3] or ""),
                "like_count": int(r[4] or 0),
                "comment_count": int(r[5] or 0),
            }
        )
    return rows


def _fetch_comment(conn: sqlite3.Connection, platform: str, limit: int) -> List[Dict[str, Any]]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT comment_id, content_id, IFNULL(parent_comment_id,''), IFNULL(comment_text,''), IFNULL(like_count,0)
        FROM dwd_comment
        WHERE platform = ?
        ORDER BY IFNULL(fetched_at, '') DESC
        LIMIT ?
        """,
        (platform, limit),
    )
    rows = []
    for r in cur.fetchall():
        rows.append(
            {
                "comment_id": str(r[0] or ""),
                "content_id": str(r[1] or ""),
                "parent_comment_id": str(r[2] or ""),
                "comment_text": str(r[3] or ""),
                "like_count": int(r[4] or 0),
            }
        )
    return rows


def _classify(client: DeepSeekClient, text: str, retries: int = 0) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for attempt in range(retries + 1):
        try:
            result = client.classify_rhetoric(text) or {}
            break
        except Exception as e:
            if attempt >= retries:
                result = {"label": "neutral", "score": 0.0, "reason": f"deepseek_error:{type(e).__name__}"}
                break
            time.sleep(1.5 * (attempt + 1))
    label = str(result.get("label") or "neutral").strip().lower()
    if label not in {"positive", "neutral", "negative"}:
        label = "neutral"
    score = float(result.get("score") or 0.0)
    reason = str(result.get("reason") or "")
    stance = str(result.get("stance") or "informational")
    rhetoric = result.get("rhetoric") if isinstance(result.get("rhetoric"), list) else []
    return {
        "label": label,
        "score": score,
        "reason": reason,
        "stance": stance,
        "rhetoric": rhetoric,
    }


_thread_local = local()


def _get_thread_client() -> DeepSeekClient:
    c = getattr(_thread_local, "client", None)
    if c is None:
        cfg = load_deepseek_config()
        c = DeepSeekClient(cfg)
        _thread_local.client = c
    return c


def main() -> int:
    args = parse_args()
    run_id = args.run_id.strip() or now_run_id()
    paths = ensure_project_layout(args.project)
    db_path = Path(args.db_path) if args.db_path else (paths.meta / "warehouse.sqlite")

    cfg = load_deepseek_config()

    conn = sqlite3.connect(str(db_path))
    content_rows = _fetch_content(conn, platform=args.platform, limit=args.content_limit)
    comment_rows = _fetch_comment(conn, platform=args.platform, limit=args.comment_limit)
    conn.close()

    content_results: List[Dict[str, Any]] = []
    comment_results: List[Dict[str, Any]] = []

    tasks: List[Tuple[str, Dict[str, Any], str]] = []
    for row in content_rows:
        text = (row["title"] + "\n" + row["content_text"]).strip()[:3500]
        if text:
            tasks.append(("content", row, text))
    for row in comment_rows:
        text = row["comment_text"].strip()[:1200]
        if text:
            tasks.append(("comment", row, text))

    def work(item: Tuple[str, Dict[str, Any], str]) -> Tuple[str, Dict[str, Any], Dict[str, Any]]:
        entity_type, row, text = item
        client = _get_thread_client()
        cls = _classify(client, text, retries=max(0, args.retries))
        return entity_type, row, cls

    workers = max(1, int(args.workers))
    if workers == 1:
        results = [work(t) for t in tasks]
    else:
        results = []
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futures = [ex.submit(work, t) for t in tasks]
            for f in as_completed(futures):
                results.append(f.result())

    for entity_type, row, cls in results:
        if entity_type == "content":
            content_results.append(
                {
                    "entity_type": "content",
                    "content_id": row["content_id"],
                    "url": row["url"],
                    "title": row["title"],
                    "like_count": row["like_count"],
                    "comment_count": row["comment_count"],
                    "sentiment_label": cls["label"],
                    "sentiment_score": cls["score"],
                    "stance": cls["stance"],
                    "rhetoric": cls["rhetoric"],
                    "reason": cls["reason"],
                    "analyzed_at": _now_iso(),
                }
            )
        else:
            comment_results.append(
                {
                    "entity_type": "comment",
                    "comment_id": row["comment_id"],
                    "content_id": row["content_id"],
                    "parent_comment_id": row["parent_comment_id"],
                    "comment_text": row["comment_text"],
                    "like_count": row["like_count"],
                    "sentiment_label": cls["label"],
                    "sentiment_score": cls["score"],
                    "stance": cls["stance"],
                    "rhetoric": cls["rhetoric"],
                    "reason": cls["reason"],
                    "analyzed_at": _now_iso(),
                }
            )

    all_rows = content_results + comment_results
    neg_content = [r for r in content_results if r["sentiment_label"] == "negative"]
    neg_comment = [r for r in comment_results if r["sentiment_label"] == "negative"]

    raw_path = build_artifact_path(
        project=args.project,
        platform=args.platform,
        entity="sentiment_eval",
        stage="raw",
        run_id=run_id,
        ext="jsonl",
    )
    write_jsonl(raw_path, all_rows)

    summary = {
        "run_id": run_id,
        "project": args.project,
        "platform": args.platform,
        "model_version": cfg.model,
        "content_total": len(content_results),
        "comment_total": len(comment_results),
        "negative_content_count": len(neg_content),
        "negative_comment_count": len(neg_comment),
        "generated_at": _now_iso(),
    }
    summary_path = build_artifact_path(
        project=args.project,
        platform=args.platform,
        entity="sentiment_eval",
        stage="review",
        run_id=run_id,
        ext="json",
    )
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    report_path = build_artifact_path(
        project=args.project,
        platform=args.platform,
        entity="sentiment_eval_validation",
        stage="review",
        run_id=run_id,
        ext="md",
    )

    lines = [
        f"# 舆情负面识别检验（{run_id})",
        "",
        f"- project: `{args.project}`",
        f"- platform: `{args.platform}`",
        f"- model: `{cfg.model}`",
        f"- content_total: {len(content_results)}",
        f"- comment_total: {len(comment_results)}",
        f"- negative_content_count: {len(neg_content)}",
        f"- negative_comment_count: {len(neg_comment)}",
        "",
        "## 负面正文样本",
    ]
    for i, item in enumerate(neg_content[:20], start=1):
        title = (item.get("title") or "").strip() or "(empty)"
        lines.append(f"{i}. `{item['content_id']}` score={item['sentiment_score']:.3f} title={title[:120]}")
        if item.get("reason"):
            lines.append(f"   - reason: {item['reason'][:160]}")
        if item.get("url"):
            lines.append(f"   - url: {item['url']}")

    lines.extend(["", "## 负面评论样本"])
    for i, item in enumerate(neg_comment[:30], start=1):
        text = (item.get("comment_text") or "").replace("\n", " ").strip()
        lines.append(f"{i}. `{item['comment_id']}` score={item['sentiment_score']:.3f} text={text[:140]}")
        if item.get("reason"):
            lines.append(f"   - reason: {item['reason'][:160]}")
        lines.append(f"   - content_id: {item['content_id']}")

    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    append_run_record(
        project=args.project,
        record={
            "run_id": run_id,
            "task": "evaluate_sentiment_dwd",
            "status": "success",
            "platform": args.platform,
            "model_version": cfg.model,
            "workers": workers,
            "content_total": len(content_results),
            "comment_total": len(comment_results),
            "negative_content_count": len(neg_content),
            "negative_comment_count": len(neg_comment),
            "artifacts": {
                "raw_jsonl": str(raw_path),
                "summary_json": str(summary_path),
                "validation_report_md": str(report_path),
            },
        },
    )

    print(
        f"run_id={run_id} content_total={len(content_results)} comment_total={len(comment_results)} "
        f"neg_content={len(neg_content)} neg_comment={len(neg_comment)} report={report_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
