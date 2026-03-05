#!/usr/bin/env python3
import argparse
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.path_manager import build_artifact_path, ensure_project_layout, now_run_id
from collector.run_index import append_run_record


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Build campaign linkage impact report")
    p.add_argument("--project", required=True)
    p.add_argument("--platform", default="xiaohongshu")
    p.add_argument("--db-path", default="")
    p.add_argument("--campaign-time", default="", help="ISO time; default now-24h")
    p.add_argument("--window-hours", type=int, default=24)
    p.add_argument("--run-id", default="")
    return p.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _count(conn, platform: str, start: str, end: str):
    cur = conn.cursor()
    cur.execute(
        """
        SELECT
          COUNT(*) AS mention_count,
          COALESCE(SUM(COALESCE(like_count,0)+COALESCE(comment_count,0)+COALESCE(collect_count,0)),0) AS engagement_sum
        FROM dwd_content
        WHERE platform=? AND COALESCE(fetched_at,'') >= ? AND COALESCE(fetched_at,'') < ?
        """,
        (platform, start, end),
    )
    m = cur.fetchone() or (0, 0)

    cur.execute(
        """
        SELECT COUNT(*)
        FROM dws_risk_result
        WHERE platform=? AND target_type='content' AND risk_level IN ('L2','L3')
          AND COALESCE(analyzed_at,'') >= ? AND COALESCE(analyzed_at,'') < ?
        """,
        (platform, start, end),
    )
    neg = int((cur.fetchone() or (0,))[0] or 0)
    mention = int(m[0] or 0)
    ratio = float(neg / mention) if mention > 0 else 0.0
    return mention, neg, ratio, int(m[1] or 0)


def main() -> int:
    args = parse_args()
    run_id = args.run_id.strip() or now_run_id()
    paths = ensure_project_layout(args.project)
    db_path = Path(args.db_path) if args.db_path else (paths.meta / "warehouse.sqlite")

    if args.campaign_time:
        pivot = datetime.fromisoformat(args.campaign_time.replace("Z", "+00:00"))
    else:
        pivot = datetime.now(timezone.utc) - timedelta(hours=24)

    wh = max(1, int(args.window_hours))
    before_start = (pivot - timedelta(hours=wh)).isoformat()
    before_end = pivot.isoformat()
    after_end = (pivot + timedelta(hours=wh)).isoformat()

    conn = sqlite3.connect(str(db_path))
    b_mention, b_neg, b_ratio, b_eng = _count(conn, args.platform, before_start, before_end)
    a_mention, a_neg, a_ratio, a_eng = _count(conn, args.platform, before_end, after_end)
    conn.close()

    summary = {
      "run_id": run_id,
      "project": args.project,
      "platform": args.platform,
      "campaign_time": before_end,
      "window_hours": wh,
      "before": {"mention_count": b_mention, "negative_count": b_neg, "negative_ratio": round(b_ratio, 6), "engagement_sum": b_eng},
      "after": {"mention_count": a_mention, "negative_count": a_neg, "negative_ratio": round(a_ratio, 6), "engagement_sum": a_eng},
      "delta": {
        "mention_count": a_mention - b_mention,
        "negative_ratio": round(a_ratio - b_ratio, 6),
        "engagement_sum": a_eng - b_eng,
      },
      "generated_at": _now_iso(),
    }

    summary_path = build_artifact_path(args.project, args.platform, "campaign_impact", "review", run_id, "json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    report_path = build_artifact_path(args.project, args.platform, "campaign_impact", "review", run_id, "md")
    lines = [
      "# 内容投放联动评估报告",
      "",
      f"- run_id: `{run_id}`",
      f"- platform: `{args.platform}`",
      f"- campaign_time: `{before_end}`",
      f"- window_hours: {wh}",
      "",
      "## 前后对比",
      f"- before: {json.dumps(summary['before'], ensure_ascii=False)}",
      f"- after: {json.dumps(summary['after'], ensure_ascii=False)}",
      f"- delta: {json.dumps(summary['delta'], ensure_ascii=False)}",
    ]
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    append_run_record(
      project=args.project,
      record={
        "run_id": run_id,
        "task": "build_campaign_impact_report",
        "status": "success",
        "platform": args.platform,
        "artifacts": {"summary_json": str(summary_path), "report_md": str(report_path)},
      },
    )
    print(f"run_id={run_id} report={report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
