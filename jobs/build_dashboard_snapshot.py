#!/usr/bin/env python3
import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Build offline dashboard snapshot from local warehouse")
    p.add_argument("--project", default="evomap", help="Project name")
    p.add_argument(
        "--output",
        default="data/projects/evomap/review/common/dashboard/dashboard_snapshot.json",
        help="Output snapshot path",
    )
    return p.parse_args()


def _fetch_int(cur: sqlite3.Cursor, sql: str) -> int:
    cur.execute(sql)
    row = cur.fetchone()
    return int(row[0] if row and row[0] is not None else 0)


def _build_top_risk(cur: sqlite3.Cursor, limit: int = 10) -> List[Dict[str, Any]]:
    cur.execute(
        """
        SELECT
          r.target_id,
          r.risk_level,
          r.risk_score,
          c.title,
          c.content_text,
          c.like_count,
          c.comment_count,
          c.view_count,
          c.platform
        FROM dws_risk_result r
        LEFT JOIN dwd_content c
          ON c.platform = r.platform AND c.content_id = r.target_id
        ORDER BY r.risk_score DESC, c.comment_count DESC, c.like_count DESC
        LIMIT ?
        """,
        (limit,),
    )
    rows: List[Dict[str, Any]] = []
    for row in cur.fetchall():
        target_id, risk_level, risk_score, title, content_text, likes, comments, views, platform = row
        text = str(title or content_text or target_id or "-")
        tags = [str(risk_level or "L0")]
        engagement = int((likes or 0) + (comments or 0) * 2 + (views or 0) // 50)
        rows.append(
            {
                "id": str(target_id or ""),
                "text": text[:120],
                "tags": tags,
                "engagement": engagement,
                "platform": str(platform or "xiaohongshu"),
                "sentiment_score": float(risk_score or 0.0) / 100.0,
            }
        )
    return rows


def main() -> int:
    args = parse_args()
    project = (args.project or "evomap").strip()
    db_path = Path(f"data/projects/{project}/_meta/warehouse.sqlite")
    if not db_path.exists():
        raise FileNotFoundError(f"warehouse db not found: {db_path}")

    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()

    mention_count = _fetch_int(cur, "SELECT COUNT(1) FROM dwd_content")
    negative_count = _fetch_int(cur, "SELECT COUNT(1) FROM dws_risk_result WHERE risk_level IN ('L2', 'L3')")
    rhetoric_count = _fetch_int(cur, "SELECT COUNT(1) FROM dws_topic_result")
    high_risk = _fetch_int(cur, "SELECT COUNT(1) FROM dws_risk_result WHERE risk_level = 'L3'")
    medium_risk = _fetch_int(cur, "SELECT COUNT(1) FROM dws_risk_result WHERE risk_level = 'L2'")
    low_risk = _fetch_int(cur, "SELECT COUNT(1) FROM dws_risk_result WHERE risk_level IN ('L0','L1')")
    total_risk = max(1, high_risk + medium_risk + low_risk)
    risk_index = round((high_risk * 1.0 + medium_risk * 0.6 + low_risk * 0.15) * 100.0 / total_risk, 1)
    complaint_rate = round((negative_count * 100.0) / max(1, mention_count), 1)

    pos_ratio = max(0.0, min(100.0, 100.0 - complaint_rate * 1.5))
    neg_ratio = max(0.0, min(100.0, complaint_rate))
    neu_ratio = max(0.0, 100.0 - pos_ratio - neg_ratio)
    top_risk = _build_top_risk(cur, limit=10)
    conn.close()

    snapshot = {
        "project": project,
        "overview": {
            "risk_index": risk_index,
            "risk_level": "High Risk" if risk_index >= 70 else ("Medium Risk" if risk_index >= 40 else "Low Risk"),
            "mention_count": mention_count,
            "negative_count": negative_count,
            "rhetoric_count": rhetoric_count,
            "complaint_rate": complaint_rate,
            "sentiment": {"positive": round(pos_ratio, 1), "neutral": round(neu_ratio, 1), "negative": round(neg_ratio, 1)},
            "source_state": "Local Snapshot",
            "latest_raw_file": "data/projects/evomap/raw/common/e2e_smoke/20260303/evomap_common_e2e_smoke_raw_20260303_072614.jsonl",
            "latest_report_file": "data/projects/evomap/review/common/e2e_smoke/20260303/evomap_common_e2e_smoke_review_20260303_072614.md",
        },
        "top_risk": top_risk,
    }

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"snapshot={out_path} top_risk={len(top_risk)} mention_count={mention_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

