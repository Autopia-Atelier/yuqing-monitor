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


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Build evidence pack for high-risk content")
    p.add_argument("--project", required=True)
    p.add_argument("--platform", default="xiaohongshu")
    p.add_argument("--db-path", default="")
    p.add_argument("--top-n", type=int, default=20)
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
        SELECT
          c.platform, c.content_id, IFNULL(c.title,'') AS title, IFNULL(c.author_id,'') AS author_id,
          IFNULL(c.publish_time,'') AS publish_time, IFNULL(c.url,'') AS url,
          IFNULL(c.content_text,'') AS content,
          IFNULL(c.like_count,0) AS like_count, IFNULL(c.comment_count,0) AS comment_count,
          IFNULL(c.collect_count,0) AS collect_count, IFNULL(c.view_count,0) AS view_count,
          r.risk_level, IFNULL(r.risk_score,0) AS risk_score, IFNULL(r.reason_json,'') AS reason_json,
          r.analyzed_at
        FROM dws_risk_result r
        JOIN dwd_content c
          ON c.platform = r.platform
         AND c.content_id = r.target_id
        WHERE r.platform = ?
          AND r.target_type = 'content'
          AND r.risk_level IN ('L2','L3')
        ORDER BY r.risk_score DESC, r.analyzed_at DESC
        LIMIT ?
        """,
        (args.platform, max(1, args.top_n)),
    )
    risks = [dict(r) for r in cur.fetchall()]

    packs: List[Dict[str, Any]] = []
    for r in risks:
        content_id = str(r.get("content_id") or "")
        cur.execute(
            """
            SELECT comment_id, IFNULL(parent_comment_id,'') AS parent_comment_id, IFNULL(comment_text,'') AS comment_text,
                   IFNULL(author_id,'') AS author_id, IFNULL(like_count,0) AS like_count, IFNULL(publish_time,'') AS publish_time
            FROM dwd_comment
            WHERE platform = ? AND content_id = ?
            ORDER BY like_count DESC, publish_time DESC
            LIMIT 10
            """,
            (args.platform, content_id),
        )
        comments = [dict(x) for x in cur.fetchall()]
        trace_id = f"{args.platform}:{content_id}:{str(r.get('analyzed_at') or '')}"
        packs.append(
            {
                "trace_id": trace_id,
                "platform": args.platform,
                "content_id": content_id,
                "url": str(r.get("url") or ""),
                "author": str(r.get("author_id") or ""),
                "publish_time": str(r.get("publish_time") or ""),
                "title": str(r.get("title") or ""),
                "content": str(r.get("content") or ""),
                "engagement": {
                    "likes": int(r.get("like_count") or 0),
                    "comments": int(r.get("comment_count") or 0),
                    "collects": int(r.get("collect_count") or 0),
                    "views": int(r.get("view_count") or 0),
                },
                "risk": {
                    "level": str(r.get("risk_level") or ""),
                    "score": float(r.get("risk_score") or 0.0),
                    "reason_json": str(r.get("reason_json") or ""),
                },
                "comment_excerpt": comments,
                "generated_at": _now_iso(),
            }
        )

    conn.close()

    normalized_path = build_artifact_path(args.project, args.platform, "evidence_pack", "normalized", run_id, "json")
    normalized_path.write_text(json.dumps(packs, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {
        "run_id": run_id,
        "project": args.project,
        "platform": args.platform,
        "pack_count": len(packs),
        "generated_at": _now_iso(),
    }
    summary_path = build_artifact_path(args.project, args.platform, "evidence_pack", "review", run_id, "json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    report_path = build_artifact_path(args.project, args.platform, "evidence_pack", "review", run_id, "md")
    lines = [
        "# 高风险证据包",
        "",
        f"- run_id: `{run_id}`",
        f"- platform: `{args.platform}`",
        f"- pack_count: {len(packs)}",
        "",
    ]
    for i, p in enumerate(packs, start=1):
        lines.extend(
            [
                f"## {i}. {p['content_id']} ({p['risk']['level']} / {p['risk']['score']:.3f})",
                f"- trace_id: `{p['trace_id']}`",
                f"- url: {p['url']}",
                f"- author: {p['author']}",
                f"- publish_time: {p['publish_time']}",
                f"- engagement: {json.dumps(p['engagement'], ensure_ascii=False)}",
                "- 正文:",
                p["content"][:1200] if p["content"] else "(empty)",
                "- 评论摘录:",
            ]
        )
        if not p["comment_excerpt"]:
            lines.append("  - 无")
        else:
            for c in p["comment_excerpt"][:5]:
                text = str(c.get("comment_text") or "").replace("\n", " ").strip()
                lines.append(f"  - {c.get('comment_id','')} (likes={int(c.get('like_count') or 0)}): {text[:140]}")
        lines.append("")

    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    append_run_record(
        project=args.project,
        record={
            "run_id": run_id,
            "task": "build_evidence_pack",
            "status": "success",
            "platform": args.platform,
            "pack_count": len(packs),
            "artifacts": {
                "normalized_json": str(normalized_path),
                "summary_json": str(summary_path),
                "report_md": str(report_path),
            },
        },
    )
    print(f"run_id={run_id} pack_count={len(packs)} report={report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
