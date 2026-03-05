#!/usr/bin/env python3
import argparse
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.path_manager import build_artifact_path, ensure_project_layout, now_run_id
from collector.run_index import append_run_record
from collector.storage import write_jsonl


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Build overseas endorsement timeline (GitHub/X hints)")
    p.add_argument("--project", required=True)
    p.add_argument("--db-path", default="")
    p.add_argument("--run-id", default="")
    return p.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _contains_overseas(text: str, url: str) -> bool:
    t = (text or "").lower()
    u = (url or "").lower()
    keys = ["github", "x.com", "twitter.com", "producthunt", "reddit", "hacker news"]
    return any(k in t or k in u for k in keys)


def main() -> int:
    args = parse_args()
    run_id = args.run_id.strip() or now_run_id()
    paths = ensure_project_layout(args.project)
    db_path = Path(args.db_path) if args.db_path else (paths.meta / "warehouse.sqlite")

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    rows = [
        dict(r)
        for r in cur.execute(
            """
            SELECT platform, content_id, IFNULL(title,'') AS title, IFNULL(content_text,'') AS content_text,
                   IFNULL(url,'') AS url, IFNULL(fetched_at,'') AS fetched_at,
                   IFNULL(like_count,0) AS like_count, IFNULL(comment_count,0) AS comment_count, IFNULL(collect_count,0) AS collect_count
            FROM dwd_content
            ORDER BY fetched_at ASC
            """
        ).fetchall()
    ]

    events: List[Dict[str, Any]] = []
    for r in rows:
        if _contains_overseas(str(r.get("content_text") or ""), str(r.get("url") or "")):
            ts = str(r.get("fetched_at") or "")
            try:
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            except Exception:
                dt = datetime.now(timezone.utc)
            before_start = (dt - timedelta(hours=24)).isoformat()
            before_end = dt.isoformat()
            after_end = (dt + timedelta(hours=24)).isoformat()
            cur.execute(
                """
                SELECT COUNT(*)
                FROM dwd_content
                WHERE COALESCE(fetched_at,'') >= ? AND COALESCE(fetched_at,'') < ?
                """,
                (before_start, before_end),
            )
            before_cnt = int((cur.fetchone() or (0,))[0] or 0)
            cur.execute(
                """
                SELECT COUNT(*)
                FROM dwd_content
                WHERE COALESCE(fetched_at,'') >= ? AND COALESCE(fetched_at,'') < ?
                """,
                (before_end, after_end),
            )
            after_cnt = int((cur.fetchone() or (0,))[0] or 0)
            events.append(
                {
                    "event_time": ts,
                    "platform": str(r.get("platform") or ""),
                    "content_id": str(r.get("content_id") or ""),
                    "url": str(r.get("url") or ""),
                    "title": str(r.get("title") or ""),
                    "before_24h_mentions": before_cnt,
                    "after_24h_mentions": after_cnt,
                    "delta_mentions": after_cnt - before_cnt,
                }
            )
    conn.close()

    normalized_path = build_artifact_path(args.project, "common", "overseas_endorsement", "normalized", run_id, "jsonl")
    write_jsonl(normalized_path, events)
    summary = {
        "run_id": run_id,
        "project": args.project,
        "event_count": len(events),
        "generated_at": _now_iso(),
    }
    summary_path = build_artifact_path(args.project, "common", "overseas_endorsement", "review", run_id, "json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    report_path = build_artifact_path(args.project, "common", "overseas_endorsement", "review", run_id, "md")
    lines = ["# 海外背书事件时间线", "", f"- run_id: `{run_id}`", f"- event_count: {len(events)}", ""]
    if not events:
        lines.append("- 当前未识别到海外背书事件")
    else:
        for i, e in enumerate(events[:50], start=1):
            lines.append(f"{i}. {e['event_time']} | {e['platform']} | {e['content_id']} | delta_24h={e['delta_mentions']}")
            lines.append(f"   - url: {e['url']}")
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    append_run_record(
        project=args.project,
        record={
            "run_id": run_id,
            "task": "build_overseas_endorsement_timeline",
            "status": "success",
            "platform": "common",
            "event_count": len(events),
            "artifacts": {
                "normalized_jsonl": str(normalized_path),
                "summary_json": str(summary_path),
                "report_md": str(report_path),
            },
        },
    )
    print(f"run_id={run_id} event_count={len(events)} report={report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
