#!/usr/bin/env python3
import argparse
import json
import sqlite3
import sys
from collections import defaultdict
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
    p = argparse.ArgumentParser(description="Build same-platform propagation chain")
    p.add_argument("--project", required=True)
    p.add_argument("--platform", default="xiaohongshu")
    p.add_argument("--db-path", default="")
    p.add_argument("--top-amplified", type=int, default=30)
    p.add_argument("--run-id", default="")
    return p.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _depth_of(comment_id: str, parent_map: Dict[str, str]) -> int:
    depth = 1
    seen = set()
    cur = comment_id
    while parent_map.get(cur):
        p = parent_map[cur]
        if not p or p in seen:
            break
        seen.add(p)
        depth += 1
        cur = p
    return depth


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
        SELECT platform, content_id, IFNULL(title,'') AS title, IFNULL(url,'') AS url,
               IFNULL(publish_time,'') AS publish_time, IFNULL(comment_count,0) AS comment_count,
               IFNULL(like_count,0) AS like_count
        FROM dwd_content
        WHERE platform = ?
        """,
        (args.platform,),
    )
    contents = [dict(r) for r in cur.fetchall()]

    cur.execute(
        """
        SELECT platform, content_id, comment_id, IFNULL(parent_comment_id,'') AS parent_comment_id,
               IFNULL(comment_text,'') AS comment_text, IFNULL(like_count,0) AS like_count,
               IFNULL(publish_time,'') AS publish_time
        FROM dwd_comment
        WHERE platform = ?
        """,
        (args.platform,),
    )
    comments = [dict(r) for r in cur.fetchall()]
    conn.close()

    parent_map: Dict[str, str] = {}
    comments_by_content: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for c in comments:
        cid = str(c.get("comment_id") or "")
        pid = str(c.get("parent_comment_id") or "")
        if cid:
            parent_map[cid] = pid
        comments_by_content[str(c.get("content_id") or "")].append(c)

    edges: List[Dict[str, Any]] = []
    amplified: List[Dict[str, Any]] = []

    # Build edges from comments directly to avoid losing links when content table has missing rows.
    for c in comments:
        content_id = str(c.get("content_id") or "")
        parent = str(c.get("parent_comment_id") or "")
        src = parent if parent else content_id
        edges.append(
            {
                "platform": args.platform,
                "edge_type": "comment_reply" if parent else "content_comment",
                "source_id": src,
                "target_id": str(c.get("comment_id") or ""),
                "source_content_id": content_id,
                "publish_time": str(c.get("publish_time") or ""),
            }
        )

    for content_id, nodes in comments_by_content.items():
        nodes_sorted = sorted(nodes, key=lambda x: int(x.get("like_count") or 0), reverse=True)
        for c in nodes_sorted[: max(1, args.top_amplified)]:
            depth = _depth_of(str(c.get("comment_id") or ""), parent_map)
            if int(c.get("like_count") or 0) >= 1:
                amplified.append(
                    {
                        "platform": args.platform,
                        "source_content_id": content_id,
                        "amplified_comment_id": str(c.get("comment_id") or ""),
                        "parent_comment_id": str(c.get("parent_comment_id") or ""),
                        "depth": depth,
                        "like_count": int(c.get("like_count") or 0),
                        "comment_text": str(c.get("comment_text") or ""),
                        "publish_time": str(c.get("publish_time") or ""),
                    }
                )

    chain_rows = {
        "generated_at": _now_iso(),
        "platform": args.platform,
        "content_count": len(contents),
        "comment_count": len(comments),
        "edge_count": len(edges),
        "amplified_count": len(amplified),
    }

    normalized_path = build_artifact_path(args.project, args.platform, "propagation_chain", "normalized", run_id, "jsonl")
    write_jsonl(normalized_path, edges + amplified)

    summary_path = build_artifact_path(args.project, args.platform, "propagation_chain", "review", run_id, "json")
    summary_path.write_text(json.dumps(chain_rows, ensure_ascii=False, indent=2), encoding="utf-8")

    report_path = build_artifact_path(args.project, args.platform, "propagation_chain", "review", run_id, "md")
    amplified_sorted = sorted(amplified, key=lambda x: (x["like_count"], -x["depth"]), reverse=True)
    lines = [
        "# 同平台传播链路报告",
        "",
        f"- run_id: `{run_id}`",
        f"- platform: `{args.platform}`",
        f"- content_count: {len(contents)}",
        f"- comment_count: {len(comments)}",
        f"- edge_count: {len(edges)}",
        f"- amplified_count: {len(amplified)}",
        "",
        "## 放大节点 Top",
    ]
    if not amplified_sorted:
        lines.append("- 无")
    for i, a in enumerate(amplified_sorted[:20], start=1):
        text = str(a.get("comment_text") or "").replace("\n", " ").strip()
        lines.append(
            f"{i}. source={a['source_content_id']} comment={a['amplified_comment_id']} depth={a['depth']} likes={a['like_count']}"
        )
        lines.append(f"   - text: {text[:140]}")

    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    append_run_record(
        project=args.project,
        record={
            "run_id": run_id,
            "task": "build_propagation_chain",
            "status": "success",
            "platform": args.platform,
            "summary": chain_rows,
            "artifacts": {
                "normalized_jsonl": str(normalized_path),
                "summary_json": str(summary_path),
                "validation_report_md": str(report_path),
            },
        },
    )
    print(f"run_id={run_id} edge_count={len(edges)} report={report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
