#!/usr/bin/env python3
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.storage import write_jsonl
from collector.path_manager import resolve_legacy_output_base


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Normalize collected post JSONL into unified records")
    p.add_argument("--input-jsonl", required=True, help="Input JSONL path")
    p.add_argument("--project", default="evomap", help="Project name")
    p.add_argument("--output-dir", default="data/normalized", help="Output base directory")
    p.add_argument("--source", default="xiaohongshu", help="Data source/platform")
    return p.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_int(v: Any) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _to_iso(v: Any) -> str:
    if v is None or v == "":
        return ""
    if isinstance(v, (int, float)):
        ts = float(v)
        if ts > 10_000_000_000:
            ts = ts / 1000.0
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    s = str(v).strip()
    if s.isdigit():
        ts = float(s)
        if ts > 10_000_000_000:
            ts = ts / 1000.0
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    return s


def _clean_text(text: str) -> str:
    s = text.replace("\r", "\n")
    s = re.sub(r"\n{3,}", "\n\n", s)
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()


def _extract_content(row: Dict[str, Any]) -> Dict[str, str]:
    full_desc = str(row.get("full_desc") or "").strip()
    content_text = str(row.get("content_text") or "").strip()
    desc = str(row.get("desc") or "").strip()
    summary_desc = str(row.get("summary_desc") or "").strip()

    content_full = full_desc or content_text or desc or summary_desc
    content_summary = summary_desc or desc
    return {
        "content_full": content_full,
        "content_summary": content_summary,
        "content_clean": _clean_text(content_full),
    }


def _build_url(source: str, platform_post_id: str, row: Dict[str, Any]) -> str:
    explicit = str(row.get("url") or row.get("note_url") or "").strip()
    if explicit:
        return explicit
    if source == "xiaohongshu" and platform_post_id:
        return f"https://www.xiaohongshu.com/explore/{platform_post_id}"
    return ""


def _doc_id(source: str, platform_post_id: str, url: str) -> str:
    raw = f"{source}:{platform_post_id}:{url}".encode("utf-8")
    return hashlib.sha1(raw).hexdigest()


def _normalize_row(row: Dict[str, Any], source: str, crawl_id: str) -> Optional[Dict[str, Any]]:
    platform_post_id = str(row.get("note_id") or row.get("id") or row.get("post_id") or "").strip()
    if not platform_post_id:
        return None

    title = str(row.get("title") or "").strip()
    content = _extract_content(row)
    url = _build_url(source, platform_post_id, row)

    published_raw = row.get("published_at")
    if published_raw is None:
        published_raw = row.get("publish_time")
    if published_raw is None:
        published_raw = row.get("timestamp")

    like_count = _safe_int(row.get("like_count", row.get("liked_count", 0)))
    comment_count = _safe_int(row.get("comment_count", row.get("comments_count", 0)))
    share_count = _safe_int(row.get("share_count", row.get("shared_count", 0)))
    collect_count = _safe_int(row.get("collect_count", row.get("collected_count", 0)))
    view_count = _safe_int(row.get("view_count", row.get("views_count", 0)))

    return {
        "doc_id": _doc_id(source, platform_post_id, url),
        "source": source,
        "platform_post_id": platform_post_id,
        "url": url,
        "title": title,
        "content_full": content["content_full"],
        "content_clean": content["content_clean"],
        "content_summary": content["content_summary"],
        "author_id": str(row.get("author_id") or "").strip(),
        "author_name": str(row.get("author_nickname") or row.get("author") or "").strip(),
        "published_at": _to_iso(published_raw),
        "lang": "zh",
        "engagement": {
            "views": view_count,
            "likes": like_count,
            "comments": comment_count,
            "shares": share_count,
            "collects": collect_count,
        },
        "crawl_id": crawl_id,
        "ingested_at": _now_iso(),
        "raw_ref": {
            "input_file": str(row.get("_input_file") or ""),
        },
    }


def _iter_jsonl(path: Path) -> Iterable[Dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def main() -> int:
    args = parse_args()
    in_path = Path(args.input_jsonl)
    if not in_path.exists():
        raise FileNotFoundError(f"Input not found: {in_path}")

    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    base_dir = resolve_legacy_output_base(Path(args.output_dir), project=args.project)
    out_dir = base_dir / day
    out_dir.mkdir(parents=True, exist_ok=True)

    crawl_id = in_path.stem
    out_path = out_dir / f"normalize_{crawl_id}.jsonl"

    dedup: Dict[str, Dict[str, Any]] = {}
    for row in _iter_jsonl(in_path):
        row["_input_file"] = str(in_path)
        n = _normalize_row(row, source=args.source.strip().lower(), crawl_id=crawl_id)
        if n is None:
            continue
        if not n["content_full"]:
            continue

        pid = n["platform_post_id"]
        if pid not in dedup:
            dedup[pid] = n
            continue

        # Keep the richer record: prefer longer text, then higher engagement sum.
        cur = dedup[pid]
        cur_len = len(str(cur.get("content_full") or ""))
        new_len = len(str(n.get("content_full") or ""))
        if new_len > cur_len:
            dedup[pid] = n
            continue

        cur_eng = cur.get("engagement", {}) if isinstance(cur.get("engagement"), dict) else {}
        new_eng = n.get("engagement", {}) if isinstance(n.get("engagement"), dict) else {}
        cur_sum = _safe_int(cur_eng.get("views")) + _safe_int(cur_eng.get("likes")) + _safe_int(cur_eng.get("comments")) + _safe_int(cur_eng.get("shares")) + _safe_int(cur_eng.get("collects"))
        new_sum = _safe_int(new_eng.get("views")) + _safe_int(new_eng.get("likes")) + _safe_int(new_eng.get("comments")) + _safe_int(new_eng.get("shares")) + _safe_int(new_eng.get("collects"))
        if new_sum > cur_sum:
            dedup[pid] = n

    normalized = list(dedup.values())

    write_jsonl(out_path, normalized)
    print(f"input={in_path} normalized={len(normalized)} output={out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
