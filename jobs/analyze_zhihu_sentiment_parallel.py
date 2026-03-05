#!/usr/bin/env python3
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from threading import local
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.deepseek_client import DeepSeekClient, load_deepseek_config
from collector.path_manager import build_artifact_path, ensure_project_layout, now_run_id
from collector.run_index import append_run_record
from collector.storage import write_jsonl


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Parallel sentiment analysis for Zhihu normalized content.")
    p.add_argument("--project", default="evomap")
    p.add_argument("--platform", default="zhihu")
    p.add_argument("--input-jsonl", required=True)
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--retries", type=int, default=0)
    p.add_argument("--max-records", type=int, default=0)
    return p.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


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
            r = _get_client().classify_rhetoric(text) or {}
            label = str(r.get("label") or "neutral").strip().lower()
            if label not in {"positive", "neutral", "negative"}:
                label = "neutral"
            return {
                "sentiment_label": label,
                "sentiment_score": float(r.get("score") or 0.0),
                "reason": str(r.get("reason") or ""),
                "stance": str(r.get("stance") or "informational"),
                "rhetoric": r.get("rhetoric") if isinstance(r.get("rhetoric"), list) else [],
            }
        except Exception as e:
            if i >= retries:
                return {
                    "sentiment_label": "neutral",
                    "sentiment_score": 0.0,
                    "reason": f"deepseek_error:{type(e).__name__}",
                    "stance": "informational",
                    "rhetoric": [],
                }
            time.sleep(1.0 * (i + 1))
    return {
        "sentiment_label": "neutral",
        "sentiment_score": 0.0,
        "reason": "",
        "stance": "informational",
        "rhetoric": [],
    }


def main() -> int:
    args = parse_args()
    run_id = now_run_id()
    ensure_project_layout(args.project)
    cfg = load_deepseek_config()

    in_path = Path(args.input_jsonl).resolve()
    records: List[Dict[str, Any]] = []
    with in_path.open("r", encoding="utf-8") as f:
        for line in f:
            if args.max_records and len(records) >= args.max_records:
                break
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            text = str(row.get("content_clean") or row.get("content_full") or "").strip()
            if not text:
                continue
            records.append(row)

    def worker(row: Dict[str, Any]) -> Dict[str, Any]:
        text = str(row.get("content_clean") or row.get("content_full") or "").strip()[:6000]
        cls = _classify(text, retries=max(0, args.retries))
        out = dict(row)
        out.update(cls)
        out["analyzed_at"] = _now_iso()
        return out

    analyzed: List[Dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futures = [ex.submit(worker, r) for r in records]
        for f in as_completed(futures):
            analyzed.append(f.result())

    analyzed.sort(key=lambda x: str(x.get("content_id") or ""))
    negatives = [r for r in analyzed if r.get("sentiment_label") == "negative"]
    negatives.sort(key=lambda x: float(x.get("sentiment_score", 0.0)), reverse=True)

    raw_out = build_artifact_path(args.project, args.platform, "sentiment_analysis", "raw", run_id, "jsonl")
    write_jsonl(raw_out, analyzed)

    summary = {
        "run_id": run_id,
        "project": args.project,
        "platform": args.platform,
        "model_version": cfg.model,
        "input_jsonl": str(in_path),
        "total_analyzed": len(analyzed),
        "negative_count": len(negatives),
        "workers": args.workers,
        "retries": args.retries,
        "generated_at": _now_iso(),
    }
    summary_out = build_artifact_path(args.project, args.platform, "sentiment_analysis", "review", run_id, "json")
    summary_out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    report_out = build_artifact_path(args.project, args.platform, "sentiment_analysis_validation", "review", run_id, "md")
    lines = [
        "# Zhihu 舆情分析报告（并发 DeepSeek）",
        "",
        f"- run_id: `{run_id}`",
        f"- model: `{cfg.model}`",
        f"- total_analyzed: {len(analyzed)}",
        f"- negative_count: {len(negatives)}",
        f"- workers: {args.workers}",
        "",
        "## 负面正文（全量）",
    ]
    if not negatives:
        lines.append("- 无")
    for i, r in enumerate(negatives, start=1):
        title = str(r.get("title") or "").strip() or "(empty)"
        lines.append(
            f"{i}. `{r.get('entity_type','')}` `{r.get('content_id','')}` score={float(r.get('sentiment_score',0.0)):.3f} title={title[:120]}"
        )
        reason = str(r.get("reason") or "").strip()
        if reason:
            lines.append(f"   - reason: {reason[:220]}")
        url = str(r.get("url") or "").strip()
        if url:
            lines.append(f"   - url: {url}")
    report_out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    append_run_record(
        project=args.project,
        record={
            "run_id": run_id,
            "task": "analyze_zhihu_sentiment_parallel",
            "status": "success",
            "platform": args.platform,
            "model_version": cfg.model,
            "workers": args.workers,
            "total_analyzed": len(analyzed),
            "negative_count": len(negatives),
            "artifacts": {
                "raw_jsonl": str(raw_out),
                "summary_json": str(summary_out),
                "report_md": str(report_out),
            },
        },
    )

    print(
        f"run_id={run_id} total={len(analyzed)} negative={len(negatives)} "
        f"raw={raw_out} report={report_out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
