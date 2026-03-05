#!/usr/bin/env python3
import argparse
import json
import operator
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.path_manager import build_artifact_path, ensure_project_layout, now_run_id
from collector.run_index import append_run_record
from collector.storage import write_jsonl

OPS = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "=": operator.eq,
    "!=": operator.ne,
}


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Build alert hits from 30m metrics")
    p.add_argument("--project", required=True)
    p.add_argument("--platform", default="xiaohongshu")
    p.add_argument("--db-path", default="")
    p.add_argument("--rules-path", default="config/alert_rules.yaml")
    p.add_argument("--window-minutes", type=int, default=30)
    p.add_argument("--run-id", default="")
    return p.parse_args()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat()


def _load_rules(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _ensure_tables(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS cfg_alert_rule (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          rule_name TEXT NOT NULL UNIQUE,
          platform TEXT NOT NULL DEFAULT '*',
          metric TEXT NOT NULL,
          operator TEXT NOT NULL,
          threshold REAL NOT NULL,
          window_size TEXT NOT NULL DEFAULT '30m',
          priority TEXT NOT NULL DEFAULT 'P2',
          version TEXT,
          enabled INTEGER NOT NULL DEFAULT 1,
          created_at TEXT NOT NULL DEFAULT (datetime('now')),
          updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS dwd_alert_hit (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          platform TEXT NOT NULL,
          rule_name TEXT NOT NULL,
          rule_version TEXT,
          metric TEXT NOT NULL,
          metric_value REAL NOT NULL,
          threshold REAL NOT NULL,
          window_start TEXT NOT NULL,
          window_end TEXT NOT NULL,
          hit_status TEXT NOT NULL DEFAULT 'hit',
          source_refs_json TEXT,
          created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        """
    )


def _upsert_rules(conn: sqlite3.Connection, version: str, rules: List[Dict[str, Any]]) -> int:
    sql = """
    INSERT INTO cfg_alert_rule (rule_name, platform, metric, operator, threshold, window_size, priority, version, enabled)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(rule_name) DO UPDATE SET
      platform=excluded.platform,
      metric=excluded.metric,
      operator=excluded.operator,
      threshold=excluded.threshold,
      window_size=excluded.window_size,
      priority=excluded.priority,
      version=excluded.version,
      enabled=excluded.enabled,
      updated_at=datetime('now')
    """
    cur = conn.cursor()
    n = 0
    for r in rules:
        cur.execute(
            sql,
            (
                str(r.get("rule_name") or "").strip(),
                str(r.get("platform") or "*").strip() or "*",
                str(r.get("metric") or "").strip(),
                str(r.get("operator") or ">=").strip(),
                float(r.get("threshold") or 0.0),
                f"{int(r.get('window_minutes') or 30)}m",
                str(r.get("priority") or "P2").strip(),
                version,
                1 if bool(r.get("enabled", True)) else 0,
            ),
        )
        n += 1
    conn.commit()
    return n


def _window_metrics(conn: sqlite3.Connection, platform: str, window_start: str, window_end: str) -> Dict[str, Any]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT
          COUNT(*) AS mention_count,
          COALESCE(SUM(COALESCE(like_count,0) + COALESCE(comment_count,0) + COALESCE(collect_count,0)), 0) AS engagement_sum
        FROM dwd_content
        WHERE platform = ?
          AND COALESCE(fetched_at,'') >= ?
          AND COALESCE(fetched_at,'') < ?
        """,
        (platform, window_start, window_end),
    )
    m = cur.fetchone() or (0, 0)

    cur.execute(
        """
        SELECT COUNT(*)
        FROM dws_risk_result
        WHERE platform = ?
          AND target_type = 'content'
          AND risk_level IN ('L2','L3')
          AND COALESCE(analyzed_at,'') >= ?
          AND COALESCE(analyzed_at,'') < ?
        """,
        (platform, window_start, window_end),
    )
    neg = int((cur.fetchone() or (0,))[0] or 0)
    mention = int(m[0] or 0)
    ratio = float(neg / mention) if mention > 0 else 0.0

    cur.execute(
        """
        SELECT content_id
        FROM dwd_content
        WHERE platform = ?
          AND COALESCE(fetched_at,'') >= ?
          AND COALESCE(fetched_at,'') < ?
        ORDER BY (COALESCE(like_count,0)+COALESCE(comment_count,0)+COALESCE(collect_count,0)) DESC
        LIMIT 20
        """,
        (platform, window_start, window_end),
    )
    refs = [str(r[0] or "") for r in cur.fetchall() if str(r[0] or "")]

    return {
        "mention_count": mention,
        "negative_count": neg,
        "negative_ratio": round(ratio, 6),
        "engagement_sum": int(m[1] or 0),
        "source_content_ids": refs,
    }


def main() -> int:
    args = parse_args()
    run_id = args.run_id.strip() or now_run_id()
    paths = ensure_project_layout(args.project)
    db_path = Path(args.db_path) if args.db_path else (paths.meta / "warehouse.sqlite")
    cfg = _load_rules((ROOT_DIR / args.rules_path).resolve())

    conn = sqlite3.connect(str(db_path))
    _ensure_tables(conn)

    version = str(cfg.get("version") or "v1")
    rules = [r for r in cfg.get("rules", []) if isinstance(r, dict)]
    _upsert_rules(conn, version=version, rules=rules)

    w_end_dt = _now()
    w_start_dt = w_end_dt - timedelta(minutes=max(1, args.window_minutes))
    window_start = w_start_dt.isoformat()
    window_end = w_end_dt.isoformat()

    metrics = _window_metrics(conn, platform=args.platform, window_start=window_start, window_end=window_end)

    hit_rows: List[Dict[str, Any]] = []
    for rule in rules:
        if not bool(rule.get("enabled", True)):
            continue
        r_platform = str(rule.get("platform") or "*")
        if r_platform not in {"*", args.platform}:
            continue
        metric = str(rule.get("metric") or "").strip()
        op = str(rule.get("operator") or ">=").strip()
        if metric not in metrics or op not in OPS:
            continue
        value = float(metrics[metric])
        threshold = float(rule.get("threshold") or 0.0)
        if OPS[op](value, threshold):
            hit_rows.append(
                {
                    "platform": args.platform,
                    "rule_name": str(rule.get("rule_name") or ""),
                    "rule_version": version,
                    "metric": metric,
                    "metric_value": value,
                    "threshold": threshold,
                    "window_start": window_start,
                    "window_end": window_end,
                    "hit_status": "hit",
                    "source_refs_json": json.dumps(metrics.get("source_content_ids", []), ensure_ascii=False),
                    "created_at": _now_iso(),
                }
            )

    if hit_rows:
        conn.executemany(
            """
            INSERT INTO dwd_alert_hit (platform, rule_name, rule_version, metric, metric_value, threshold, window_start, window_end, hit_status, source_refs_json, created_at)
            VALUES (:platform, :rule_name, :rule_version, :metric, :metric_value, :threshold, :window_start, :window_end, :hit_status, :source_refs_json, :created_at)
            """,
            hit_rows,
        )
        conn.commit()
    conn.close()

    raw_path = build_artifact_path(args.project, args.platform, "alert_hit", "raw", run_id, "jsonl")
    write_jsonl(raw_path, [{"window_metrics": metrics, "hit": r} for r in hit_rows] or [{"window_metrics": metrics, "hit": None}])

    summary = {
        "run_id": run_id,
        "project": args.project,
        "platform": args.platform,
        "rule_version": version,
        "window_start": window_start,
        "window_end": window_end,
        "window_metrics": metrics,
        "rule_count": len(rules),
        "hit_count": len(hit_rows),
        "generated_at": _now_iso(),
    }
    summary_path = build_artifact_path(args.project, args.platform, "alert_hit", "review", run_id, "json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    report_path = build_artifact_path(args.project, args.platform, "alert_hit_validation", "review", run_id, "md")
    lines = [
        "# 阈值告警命中报告",
        "",
        f"- run_id: `{run_id}`",
        f"- platform: `{args.platform}`",
        f"- window: `{window_start}` -> `{window_end}`",
        f"- mention_count: {metrics['mention_count']}",
        f"- negative_count: {metrics['negative_count']}",
        f"- negative_ratio: {metrics['negative_ratio']}",
        f"- engagement_sum: {metrics['engagement_sum']}",
        f"- hit_count: {len(hit_rows)}",
        "",
        "## 命中规则",
    ]
    if not hit_rows:
        lines.append("- 无")
    for i, h in enumerate(hit_rows, start=1):
        lines.append(
            f"{i}. {h['rule_name']} | metric={h['metric']} | value={h['metric_value']} | threshold={h['threshold']}"
        )
    lines.extend(
        [
            "",
            "## 产物路径",
            f"- raw_jsonl: `{raw_path}`",
            f"- summary_json: `{summary_path}`",
        ]
    )
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    append_run_record(
        project=args.project,
        record={
            "run_id": run_id,
            "task": "build_alert_hits",
            "status": "success",
            "platform": args.platform,
            "rule_version": version,
            "hit_count": len(hit_rows),
            "artifacts": {
                "raw_jsonl": str(raw_path),
                "summary_json": str(summary_path),
                "validation_report_md": str(report_path),
            },
        },
    )
    print(f"run_id={run_id} hit_count={len(hit_rows)} report={report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
