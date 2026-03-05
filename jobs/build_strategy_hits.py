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
    p = argparse.ArgumentParser(description="Match strategy template for risk items")
    p.add_argument("--project", required=True)
    p.add_argument("--platform", default="xiaohongshu")
    p.add_argument("--db-path", default="")
    p.add_argument("--templates-path", default="config/strategy_templates.yaml")
    p.add_argument("--run-id", default="")
    return p.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_templates(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _match(level: str, platform: str, templates: List[Dict[str, Any]]) -> Dict[str, Any]:
    for t in templates:
        if level in t.get("risk_levels", []) and platform in t.get("platforms", []):
            return t
    return {"template_id": "unknown", "actions": ["持续观察"], "priority": "P3"}


def main() -> int:
    args = parse_args()
    run_id = args.run_id.strip() or now_run_id()
    paths = ensure_project_layout(args.project)
    db_path = Path(args.db_path) if args.db_path else (paths.meta / "warehouse.sqlite")
    cfg = _load_templates((ROOT_DIR / args.templates_path).resolve())
    templates = [x for x in cfg.get("templates", []) if isinstance(x, dict)]

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS cfg_strategy_template (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          template_id TEXT NOT NULL UNIQUE,
          payload_json TEXT NOT NULL,
          version TEXT,
          created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS dwd_strategy_hit (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          platform TEXT NOT NULL,
          target_id TEXT NOT NULL,
          risk_level TEXT NOT NULL,
          template_id TEXT NOT NULL,
          priority TEXT NOT NULL,
          actions_json TEXT NOT NULL,
          created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )

    for t in templates:
        conn.execute(
            "INSERT OR REPLACE INTO cfg_strategy_template(template_id,payload_json,version) VALUES (?,?,?)",
            (str(t.get("template_id") or ""), json.dumps(t, ensure_ascii=False), str(cfg.get("version") or "v1")),
        )

    risks = [
        dict(r)
        for r in conn.execute(
            """
            SELECT platform, target_id, risk_level
            FROM dws_risk_result
            WHERE target_type = 'content' AND platform = ?
            ORDER BY risk_score DESC
            LIMIT 200
            """,
            (args.platform,),
        ).fetchall()
    ]

    hits: List[Dict[str, Any]] = []
    for r in risks:
        m = _match(str(r.get("risk_level") or "L0"), str(r.get("platform") or ""), templates)
        hits.append(
            {
                "platform": str(r.get("platform") or ""),
                "target_id": str(r.get("target_id") or ""),
                "risk_level": str(r.get("risk_level") or ""),
                "template_id": str(m.get("template_id") or "unknown"),
                "priority": str(m.get("priority") or "P3"),
                "actions_json": json.dumps(m.get("actions", []), ensure_ascii=False),
                "created_at": _now_iso(),
            }
        )

    if hits:
        conn.executemany(
            """
            INSERT INTO dwd_strategy_hit(platform,target_id,risk_level,template_id,priority,actions_json,created_at)
            VALUES (:platform,:target_id,:risk_level,:template_id,:priority,:actions_json,:created_at)
            """,
            hits,
        )
        conn.commit()
    conn.close()

    normalized_path = build_artifact_path(args.project, args.platform, "strategy_hit", "normalized", run_id, "jsonl")
    write_jsonl(normalized_path, hits)
    summary = {
        "run_id": run_id,
        "project": args.project,
        "platform": args.platform,
        "template_version": str(cfg.get("version") or "v1"),
        "hit_count": len(hits),
        "generated_at": _now_iso(),
    }
    summary_path = build_artifact_path(args.project, args.platform, "strategy_hit", "review", run_id, "json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    report_path = build_artifact_path(args.project, args.platform, "strategy_hit", "review", run_id, "md")
    lines = ["# 策略模板命中报告", "", f"- run_id: `{run_id}`", f"- hit_count: {len(hits)}", ""]
    for i, h in enumerate(hits[:50], start=1):
        lines.append(f"{i}. {h['target_id']} | {h['risk_level']} -> {h['template_id']} ({h['priority']})")
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    append_run_record(
        project=args.project,
        record={
            "run_id": run_id,
            "task": "build_strategy_hits",
            "status": "success",
            "platform": args.platform,
            "hit_count": len(hits),
            "artifacts": {
                "normalized_jsonl": str(normalized_path),
                "summary_json": str(summary_path),
                "report_md": str(report_path),
            },
        },
    )
    print(f"run_id={run_id} hit_count={len(hits)} report={report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
