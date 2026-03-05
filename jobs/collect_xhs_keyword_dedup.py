#!/usr/bin/env python3
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.config import load_config
from collector.storage import build_output_path
from collector.tikhub_client import TikHubClient


XHS_SEARCH_ENDPOINT = "/api/v1/xiaohongshu/app_v2/search_notes"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect Xiaohongshu keyword pages and dedup by note_id")
    parser.add_argument("--keyword", required=True, help="Search keyword")
    parser.add_argument("--page-start", type=int, default=1, help="Start page")
    parser.add_argument("--page-end", type=int, default=10, help="End page")
    parser.add_argument("--project", default="evomap", help="Project name")
    parser.add_argument("--output-dir", default="data/raw", help="Output directory")
    return parser.parse_args()


def _nested_get(data: Any, keys: List[str], default: Any = None) -> Any:
    cur = data
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


def _extract_items(response_payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    items = _nested_get(response_payload, ["data", "data", "items"], default=[])
    if not isinstance(items, list):
        items = _nested_get(response_payload, ["data", "data", "data", "items"], default=[])
    return items if isinstance(items, list) else []


def _note_id(item: Dict[str, Any]) -> str:
    note = item.get("note", {})
    if not isinstance(note, dict):
        return ""
    nid = note.get("id")
    return str(nid) if nid else ""


def _note_update_time(item: Dict[str, Any]) -> int:
    note = item.get("note", {})
    if not isinstance(note, dict):
        return 0
    try:
        return int(note.get("update_time") or 0)
    except (TypeError, ValueError):
        return 0


def _record_page(keyword: str, page: int, response: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "stage": "search",
        "platform": "xiaohongshu",
        "endpoint": XHS_SEARCH_ENDPOINT,
        "keyword": keyword,
        "params": {"keyword": keyword, "page": page},
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "response": response,
    }


def main() -> int:
    args = parse_args()
    if args.page_start < 1 or args.page_end < args.page_start:
        raise ValueError("Invalid page range")

    config = load_config()
    client = TikHubClient(config)

    output_base = Path(args.output_dir)
    raw_path = build_output_path(output_base, project=args.project)

    # raw page records
    page_records: List[Dict[str, Any]] = []

    # dedup state by note_id
    dedup: Dict[str, Dict[str, Any]] = {}

    for page in range(args.page_start, args.page_end + 1):
        resp = client.get(XHS_SEARCH_ENDPOINT, params={"keyword": args.keyword, "page": page})
        page_records.append(_record_page(args.keyword, page, resp))

        if not resp.get("ok"):
            continue

        payload = resp.get("data", {})
        items = _extract_items(payload)
        for item in items:
            if not isinstance(item, dict):
                continue
            nid = _note_id(item)
            if not nid:
                continue

            if nid not in dedup:
                dedup[nid] = {
                    "note_id": nid,
                    "item": item,
                    "dedup_meta": {
                        "appear_count": 1,
                        "first_page": page,
                        "last_page": page,
                    },
                }
            else:
                state = dedup[nid]
                meta = state["dedup_meta"]
                meta["appear_count"] += 1
                meta["last_page"] = page

                # Keep the fresher item if update_time is newer.
                if _note_update_time(item) >= _note_update_time(state["item"]):
                    state["item"] = item

    raw_path.parent.mkdir(parents=True, exist_ok=True)
    with raw_path.open("w", encoding="utf-8") as f:
        for rec in page_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    dedup_json_path = raw_path.with_name(raw_path.stem + "_dedup.json")
    dedup_jsonl_path = raw_path.with_name(raw_path.stem + "_dedup.jsonl")

    dedup_items = []
    for state in dedup.values():
        entry = {
            "note_id": state["note_id"],
            "dedup_meta": state["dedup_meta"],
            "item": state["item"],
        }
        dedup_items.append(entry)

    dedup_items.sort(key=lambda x: x["dedup_meta"]["appear_count"], reverse=True)

    summary = {
        "keyword": args.keyword,
        "page_start": args.page_start,
        "page_end": args.page_end,
        "total_page_records": len(page_records),
        "total_notes_unique": len(dedup_items),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "items": dedup_items,
    }

    dedup_json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    with dedup_jsonl_path.open("w", encoding="utf-8") as f:
        for row in dedup_items:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(
        "pages={} raw_output={} unique_notes={} dedup_json={} dedup_jsonl={}".format(
            args.page_end - args.page_start + 1,
            raw_path,
            len(dedup_items),
            dedup_json_path,
            dedup_jsonl_path,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
