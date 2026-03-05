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
    p = argparse.ArgumentParser(description="Build alert ticket queue from dwd_alert_hit")
    p.add_argument("--project", required=True)
    p.add_argument("--db-path", default="")
    p.add_argument("--run-id", default="")
    return p.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _owner(rule_name: str) -> str:
    if "negative_ratio" in rule_name:
        return "pr_team"
    if "engagement" in rule_name:
        return "ops_team"
    return "risk_team"


def main() -> int:
    args = parse_args()
    run_id = args.run_id.strip() or now_run_id()
    paths = ensure_project_layout(args.project)
    db_path = Path(args.db_path) if args.db_path else (paths.meta / "warehouse.sqlite")

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS dwd_ticket_queue (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          ticket_id TEXT NOT NULL UNIQUE,
          platform TEXT NOT NULL,
          rule_name TEXT NOT NULL,
          metric TEXT NOT NULL,
          metric_value REAL NOT NULL,
          threshold REAL NOT NULL,
          priority TEXT NOT NULL,
          owner TEXT NOT NULL,
          status TEXT NOT NULL,
          due_at TEXT,
          source_refs_json TEXT,
          created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    rows = [
        dict(r)
        for r in conn.execute(
            """
            SELECT platform, rule_name, metric, metric_value, threshold, source_refs_json, created_at
            FROM dwd_alert_hit
            ORDER BY created_at DESC
            LIMIT 100
            """
        ).fetchall()
    ]

    tickets: List[Dict[str, Any]] = []
    for i, r in enumerate(rows, start=1):
        rule_name = str(r.get("rule_name") or "")
        priority = "P1" if "negative_ratio" in rule_name else "P2"
        ticket_id = f"tk_{run_id}_{i:04d}"
        tickets.append(
            {
                "ticket_id": ticket_id,
                "platform": str(r.get("platform") or ""),
                "rule_name": rule_name,
                "metric": str(r.get("metric") or ""),
                "metric_value": float(r.get("metric_value") or 0.0),
                "threshold": float(r.get("threshold") or 0.0),
                "priority": priority,
                "owner": _owner(rule_name),
                "status": "open",
                "due_at": _now_iso(),
                "source_refs_json": str(r.get("source_refs_json") or "[]"),
                "created_at": _now_iso(),
            }
        )

    if tickets:
        conn.executemany(
            """
            INSERT OR REPLACE INTO dwd_ticket_queue
            (ticket_id, platform, rule_name, metric, metric_value, threshold, priority, owner, status, due_at, source_refs_json, created_at)
            VALUES (:ticket_id, :platform, :rule_name, :metric, :metric_value, :threshold, :priority, :owner, :status, :due_at, :source_refs_json, :created_at)
            """,
            tickets,
        )
        conn.commit()
    conn.close()

    normalized_path = build_artifact_path(args.project, "common", "ticket_queue", "normalized", run_id, "jsonl")
    write_jsonl(normalized_path, tickets)
    summary = {
        "run_id": run_id,
        "project": args.project,
        "ticket_count": len(tickets),
        "generated_at": _now_iso(),
    }
    summary_path = build_artifact_path(args.project, "common", "ticket_queue", "review", run_id, "json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    report_path = build_artifact_path(args.project, "common", "ticket_queue", "review", run_id, "md")
    lines = ["# 告警工单队列", "", f"- run_id: `{run_id}`", f"- ticket_count: {len(tickets)}", ""]
    for i, t in enumerate(tickets[:50], start=1):
        lines.append(f"{i}. {t['ticket_id']} | {t['platform']} | {t['rule_name']} | {t['priority']} | owner={t['owner']}")
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    append_run_record(
        project=args.project,
        record={
            "run_id": run_id,
            "task": "build_ticket_queue",
            "status": "success",
            "platform": "common",
            "ticket_count": len(tickets),
            "artifacts": {
                "normalized_jsonl": str(normalized_path),
                "summary_json": str(summary_path),
                "report_md": str(report_path),
            },
        },
    )
    print(f"run_id={run_id} ticket_count={len(tickets)} report={report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
