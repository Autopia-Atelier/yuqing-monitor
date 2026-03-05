#!/usr/bin/env python3
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.config import load_config
from collector.storage import build_output_path, write_jsonl
from collector.tikhub_client import TikHubClient


XHS_SEARCH_ENDPOINT = "/api/v1/xiaohongshu/app_v2/search_notes"
DETAIL_ENDPOINTS = [
    "/api/v1/xiaohongshu/app/get_note_info",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Xiaohongshu full-text pipeline: keyword -> note_ids -> detail -> processed records"
    )
    parser.add_argument("--keyword", default="", help="Keyword. If empty, prompt input at runtime.")
    parser.add_argument("--page-start", type=int, default=1, help="Start page for search")
    parser.add_argument("--page-end", type=int, default=10, help="End page for search")
    parser.add_argument("--max-notes", type=int, default=200, help="Max unique note IDs for detail fetch")
    parser.add_argument(
        "--max-empty-pages",
        type=int,
        default=5,
        help="Stop early when this many consecutive empty pages are seen after first non-empty page (0 to disable)",
    )
    parser.add_argument(
        "--max-fail-pages",
        type=int,
        default=3,
        help="Stop early when this many consecutive failed search requests are seen (0 to disable)",
    )
    parser.add_argument("--project", default="evomap", help="Project name")
    parser.add_argument("--output-dir", default="data/raw", help="Output directory")
    return parser.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _nested_get(data: Any, keys: List[str], default: Any = None) -> Any:
    cur = data
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


def _extract_search_items(wrapped_response: Dict[str, Any]) -> List[Dict[str, Any]]:
    payload = wrapped_response.get("data", {}) if isinstance(wrapped_response, dict) else {}
    items = _nested_get(payload, ["data", "data", "items"], default=[])
    if not isinstance(items, list):
        items = _nested_get(payload, ["data", "data", "data", "items"], default=[])
    return items if isinstance(items, list) else []


def _note_id_from_item(item: Dict[str, Any]) -> str:
    note = item.get("note", {}) if isinstance(item, dict) else {}
    if not isinstance(note, dict):
        return ""
    nid = note.get("id")
    return str(nid) if nid else ""


def _share_text_from_item(item: Dict[str, Any]) -> str:
    if not isinstance(item, dict):
        return ""
    note = item.get("note", {})
    if not isinstance(note, dict):
        note = {}

    candidates = [
        item.get("share_text"),
        note.get("share_text"),
        _nested_get(item, ["share_info", "share_text"]),
        _nested_get(note, ["share_info", "share_text"]),
    ]
    for value in candidates:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _dedup_key(note_id: str, share_text: str) -> str:
    if note_id:
        return "nid:" + note_id
    return "share:" + share_text


def _build_detail_params(note_id: str, share_text: str) -> Dict[str, Any]:
    # Priority: note_id first; fallback to share_text only when note_id is absent.
    if note_id:
        return {"note_id": note_id}
    return {"share_text": share_text}


def _note_update_time_from_item(item: Dict[str, Any]) -> int:
    note = item.get("note", {}) if isinstance(item, dict) else {}
    if not isinstance(note, dict):
        return 0
    try:
        return int(note.get("update_time") or 0)
    except (TypeError, ValueError):
        return 0


def _extract_detail_note(detail_payload: Dict[str, Any]) -> Dict[str, Any]:
    # Common successful shape: {"code":200,...,"data":{...}}
    if not isinstance(detail_payload, dict):
        return {}

    # app/get_note_info shape:
    # {"data": {"code":0, "data":[{"note_list":[{...note...}]}], ...}}
    outer_data = detail_payload.get("data")
    if isinstance(outer_data, dict):
        data_list = outer_data.get("data")
        if isinstance(data_list, list) and data_list:
            first_bucket = data_list[0]
            if isinstance(first_bucket, dict):
                note_list = first_bucket.get("note_list")
                if isinstance(note_list, list) and note_list:
                    first_note = note_list[0]
                    if isinstance(first_note, dict):
                        return first_note

    data_obj = detail_payload.get("data")
    if isinstance(data_obj, dict):
        # Some detail endpoints return: {"data": {"note_list": [{...}]}}
        note_list = data_obj.get("note_list")
        if isinstance(note_list, list) and note_list:
            first = note_list[0]
            if isinstance(first, dict):
                return first

        # Some variants wrap note under nested keys.
        if isinstance(data_obj.get("note"), dict):
            return data_obj.get("note")
        if isinstance(data_obj.get("note_card"), dict):
            return data_obj.get("note_card")
        return data_obj

    return {}


def _to_int(v: Any) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _record_search(keyword: str, page: int, response: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "stage": "search",
        "platform": "xiaohongshu",
        "endpoint": XHS_SEARCH_ENDPOINT,
        "keyword": keyword,
        "params": {"keyword": keyword, "page": page},
        "collected_at": _now_iso(),
        "response": response,
    }


def _record_detail(
    keyword: str,
    note_id: str,
    share_text: str,
    endpoint: str,
    params: Dict[str, Any],
    response: Dict[str, Any],
) -> Dict[str, Any]:
    return {
        "stage": "detail",
        "platform": "xiaohongshu",
        "endpoint": endpoint,
        "keyword": keyword,
        "note_id": note_id,
        "share_text": share_text,
        "params": params,
        "collected_at": _now_iso(),
        "response": response,
    }


def _process_row(
    keyword: str,
    note_id: str,
    share_text: str,
    search_item: Dict[str, Any],
    detail_note: Dict[str, Any],
    dedup_meta: Dict[str, Any],
    detail_endpoint: str,
    detail_status_code: Optional[int],
) -> Dict[str, Any]:
    search_note = search_item.get("note", {}) if isinstance(search_item, dict) else {}
    if not isinstance(search_note, dict):
        search_note = {}

    title = str(detail_note.get("title") or search_note.get("title") or "").strip()
    full_desc = str(detail_note.get("desc") or "").strip()
    summary_desc = str(search_note.get("desc") or "").strip()
    content_text = full_desc if full_desc else summary_desc

    user = detail_note.get("user") if isinstance(detail_note.get("user"), dict) else search_note.get("user", {})
    if not isinstance(user, dict):
        user = {}

    return {
        "keyword": keyword,
        "note_id": note_id,
        "share_text": share_text,
        "title": title,
        "content_text": content_text,
        "full_desc": full_desc,
        "summary_desc": summary_desc,
        "full_text_ready": bool(full_desc),
        "detail_endpoint": detail_endpoint,
        "detail_status_code": detail_status_code,
        "author_id": str(user.get("userid") or ""),
        "author_nickname": str(user.get("nickname") or ""),
        "publish_time": detail_note.get("timestamp") or search_note.get("timestamp"),
        "update_time": detail_note.get("update_time") or search_note.get("update_time"),
        "like_count": _to_int(detail_note.get("liked_count", search_note.get("liked_count"))),
        "comment_count": _to_int(detail_note.get("comments_count", search_note.get("comments_count"))),
        "collect_count": _to_int(detail_note.get("collected_count", search_note.get("collected_count"))),
        "appear_count": dedup_meta.get("appear_count", 1),
        "first_page": dedup_meta.get("first_page"),
        "last_page": dedup_meta.get("last_page"),
    }


def _write_processed_md(path: Path, keyword: str, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        f.write("# 小红书正文抓取结果\n\n")
        f.write("- keyword: `{}`\n".format(keyword))
        f.write("- total_notes: `{}`\n".format(len(rows)))
        ready = sum(1 for r in rows if r.get("full_text_ready"))
        f.write("- full_text_ready: `{}`\n\n".format(ready))

        for i, row in enumerate(rows, 1):
            f.write("## {}. {}\n".format(i, row.get("note_id", "")))
            f.write("- title: {}\n".format(row.get("title") or "(empty)"))
            f.write("- full_text_ready: `{}`\n".format(row.get("full_text_ready")))
            f.write("- appear_count: `{}`\n".format(row.get("appear_count")))
            f.write("- pages: `{} -> {}`\n".format(row.get("first_page"), row.get("last_page")))
            f.write("- detail_endpoint: `{}`\n".format(row.get("detail_endpoint") or ""))
            f.write("- content:\n\n")
            f.write((row.get("content_text") or "(empty)") + "\n\n")


def main() -> int:
    args = parse_args()

    keyword = args.keyword.strip()
    if not keyword:
        keyword = input("请输入关键词: ").strip()
    if not keyword:
        raise ValueError("Keyword is empty.")

    if args.page_start < 1 or args.page_end < args.page_start:
        raise ValueError("Invalid page range.")

    config = load_config()
    client = TikHubClient(config)

    output_base = Path(args.output_dir)
    raw_search_path = build_output_path(output_base, project=args.project)
    run_id = raw_search_path.stem

    raw_detail_path = raw_search_path.with_name(run_id + "_detail.jsonl")
    processed_jsonl_path = raw_search_path.with_name(run_id + "_processed.jsonl")
    processed_json_path = raw_search_path.with_name(run_id + "_processed.json")
    processed_md_path = raw_search_path.with_name(run_id + "_processed.md")

    # Stage 1: search pages and collect note IDs.
    search_records: List[Dict[str, Any]] = []
    dedup_by_key: Dict[str, Dict[str, Any]] = {}
    pages_scanned = 0
    saw_nonempty_page = False
    consecutive_empty_pages = 0
    consecutive_failed_pages = 0

    for page in range(args.page_start, args.page_end + 1):
        resp = client.get(XHS_SEARCH_ENDPOINT, params={"keyword": keyword, "page": page})
        search_records.append(_record_search(keyword, page, resp))
        pages_scanned += 1

        if not resp.get("ok"):
            consecutive_failed_pages += 1
            if args.max_fail_pages > 0 and consecutive_failed_pages >= args.max_fail_pages:
                break
            continue
        consecutive_failed_pages = 0

        items = _extract_search_items(resp)
        if items:
            saw_nonempty_page = True
            consecutive_empty_pages = 0
        elif saw_nonempty_page:
            consecutive_empty_pages += 1
            if args.max_empty_pages > 0 and consecutive_empty_pages >= args.max_empty_pages:
                break

        for item in items:
            if not isinstance(item, dict):
                continue
            nid = _note_id_from_item(item)
            share_text = _share_text_from_item(item)
            if not nid and not share_text:
                continue
            key = _dedup_key(nid, share_text)

            if key not in dedup_by_key:
                dedup_by_key[key] = {
                    "note_id": nid,
                    "share_text": share_text,
                    "search_item": item,
                    "dedup_meta": {
                        "appear_count": 1,
                        "first_page": page,
                        "last_page": page,
                    },
                }
            else:
                state = dedup_by_key[key]
                meta = state["dedup_meta"]
                meta["appear_count"] += 1
                meta["last_page"] = page
                if nid and not state.get("note_id"):
                    state["note_id"] = nid
                if share_text and not state.get("share_text"):
                    state["share_text"] = share_text

                if _note_update_time_from_item(item) >= _note_update_time_from_item(state["search_item"]):
                    state["search_item"] = item

    # Keep max-notes after dedup, sorted by appear_count desc.
    note_entries = list(dedup_by_key.items())
    note_entries.sort(key=lambda x: x[1]["dedup_meta"]["appear_count"], reverse=True)
    note_entries = note_entries[: args.max_notes]

    # Stage 2: detail fetch per unique note_id.
    detail_records: List[Dict[str, Any]] = []
    processed_rows: List[Dict[str, Any]] = []

    for _, state in note_entries:
        note_id = str(state.get("note_id") or "").strip()
        share_text = str(state.get("share_text") or "").strip()
        search_item = state["search_item"]
        dedup_meta = state["dedup_meta"]
        detail_params = _build_detail_params(note_id, share_text)

        selected_endpoint = ""
        selected_status = None
        selected_detail_note: Dict[str, Any] = {}

        for endpoint in DETAIL_ENDPOINTS:
            resp = client.get(endpoint, params=detail_params)
            detail_records.append(_record_detail(keyword, note_id, share_text, endpoint, detail_params, resp))

            if not resp.get("ok"):
                continue

            payload = resp.get("data", {})
            detail_note = _extract_detail_note(payload)
            selected_endpoint = endpoint
            selected_status = resp.get("status_code")
            selected_detail_note = detail_note if isinstance(detail_note, dict) else {}

            # stop at first successful detail endpoint
            break

        processed_rows.append(
            _process_row(
                keyword=keyword,
                note_id=note_id,
                share_text=share_text,
                search_item=search_item,
                detail_note=selected_detail_note,
                dedup_meta=dedup_meta,
                detail_endpoint=selected_endpoint,
                detail_status_code=selected_status,
            )
        )

    # Write outputs.
    write_jsonl(raw_search_path, search_records)
    write_jsonl(raw_detail_path, detail_records)
    write_jsonl(processed_jsonl_path, processed_rows)

    processed_json = {
        "keyword": keyword,
        "page_start": args.page_start,
        "page_end": args.page_end,
        "max_notes": args.max_notes,
        "search_records": len(search_records),
        "detail_records": len(detail_records),
        "processed_notes": len(processed_rows),
        "generated_at": _now_iso(),
        "items": processed_rows,
    }
    processed_json_path.write_text(json.dumps(processed_json, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_processed_md(processed_md_path, keyword, processed_rows)

    full_ready = sum(1 for x in processed_rows if x.get("full_text_ready"))
    print(
        "keyword={} pages_scanned={} search_records={} detail_records={} processed_notes={} full_text_ready={} "
        "search_output={} detail_output={} processed_jsonl={} processed_md={}".format(
            keyword,
            pages_scanned,
            len(search_records),
            len(detail_records),
            len(processed_rows),
            full_ready,
            raw_search_path,
            raw_detail_path,
            processed_jsonl_path,
            processed_md_path,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
