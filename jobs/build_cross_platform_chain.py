#!/usr/bin/env python3
import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.path_manager import build_artifact_path, ensure_project_layout, now_run_id
from collector.run_index import append_run_record
from collector.storage import write_jsonl


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Build cross-platform propagation chain")
    p.add_argument("--project", required=True)
    p.add_argument("--db-path", default="")
    p.add_argument("--run-id", default="")
    return p.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def main() -> int:
    args = parse_args()
    run_id = args.run_id.strip() or now_run_id()
    paths = ensure_project_layout(args.project)
    db_path = Path(args.db_path) if args.db_path else (paths.meta / "warehouse.sqlite")

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute(
        """
        SELECT platform, IFNULL(keyword_hit,'') AS keyword_hit,
               MIN(COALESCE(publish_time, fetched_at, '')) AS first_seen,
               MAX(COALESCE(publish_time, fetched_at, '')) AS last_seen,
               COUNT(*) AS mention_count
        FROM dwd_content
        GROUP BY platform, keyword_hit
        HAVING keyword_hit <> ''
        ORDER BY keyword_hit, first_seen
        """
    )
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()

    by_keyword: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        by_keyword.setdefault(str(r.get("keyword_hit") or ""), []).append(r)

    chain_rows: List[Dict[str, Any]] = []
    for keyword, items in by_keyword.items():
        items_sorted = sorted(items, key=lambda x: str(x.get("first_seen") or ""))
        if len(items_sorted) < 2:
            continue
        for i in range(len(items_sorted) - 1):
            src = items_sorted[i]
            dst = items_sorted[i + 1]
            chain_rows.append(
                {
                    "keyword": keyword,
                    "from_platform": str(src.get("platform") or ""),
                    "to_platform": str(dst.get("platform") or ""),
                    "from_first_seen": str(src.get("first_seen") or ""),
                    "to_first_seen": str(dst.get("first_seen") or ""),
                    "from_mentions": int(src.get("mention_count") or 0),
                    "to_mentions": int(dst.get("mention_count") or 0),
                    "generated_at": _now_iso(),
                }
            )

    normalized_path = build_artifact_path(args.project, "common", "cross_platform_chain", "normalized", run_id, "jsonl")
    write_jsonl(normalized_path, chain_rows)

    summary = {
        "run_id": run_id,
        "project": args.project,
        "keyword_count": len(by_keyword),
        "chain_edge_count": len(chain_rows),
        "generated_at": _now_iso(),
    }
    summary_path = build_artifact_path(args.project, "common", "cross_platform_chain", "review", run_id, "json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    report_path = build_artifact_path(args.project, "common", "cross_platform_chain", "review", run_id, "md")
    lines = [
        "# 跨平台传播链路报告",
        "",
        f"- run_id: `{run_id}`",
        f"- keyword_count: {len(by_keyword)}",
        f"- chain_edge_count: {len(chain_rows)}",
        "",
        "## 迁移链路",
    ]
    if not chain_rows:
        lines.append("- 无可识别跨平台迁移（当前可能只有单平台数据）")
    for i, e in enumerate(chain_rows, start=1):
        lines.append(
            f"{i}. keyword={e['keyword']} | {e['from_platform']} ({e['from_first_seen']}) -> {e['to_platform']} ({e['to_first_seen']})"
        )
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    append_run_record(
        project=args.project,
        record={
            "run_id": run_id,
            "task": "build_cross_platform_chain",
            "status": "success",
            "summary": summary,
            "artifacts": {
                "normalized_jsonl": str(normalized_path),
                "summary_json": str(summary_path),
                "validation_report_md": str(report_path),
            },
        },
    )
    print(f"run_id={run_id} edge_count={len(chain_rows)} report={report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
