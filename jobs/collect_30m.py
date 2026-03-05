#!/usr/bin/env python3
import argparse
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.config import load_config
from collector.keyword_loader import load_keywords
from collector.storage import build_output_path, write_jsonl
from collector.tikhub_client import TikHubClient


XHS_SEARCH_ENDPOINT = "/api/v1/xiaohongshu/app_v2/search_notes"
XHS_COMMENT_ENDPOINT = "/api/v1/xiaohongshu/app_v2/get_note_comments"
XHS_SUB_COMMENT_ENDPOINT = "/api/v1/xiaohongshu/app_v2/get_note_sub_comments"
XHS_SUB_COMMENT_FALLBACK_ENDPOINT = "/api/v1/xiaohongshu/web_v2/fetch_sub_comments"

ZHIHU_ARTICLE_ENDPOINT = "/api/v1/zhihu/web/fetch_article_search_v3"
ZHIHU_TOPIC_ENDPOINT = "/api/v1/zhihu/web/fetch_topic_search_v3"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="30-minute collector for Xiaohongshu and Zhihu")
    parser.add_argument("--keywords", default="config/keywords_seed.csv", help="Keyword CSV path")
    parser.add_argument("--project", default="evomap", help="Project name")
    parser.add_argument("--output-dir", default="data/raw", help="Output directory for JSONL files")
    parser.add_argument("--limit-keywords", type=int, default=20, help="How many keywords to collect per run")
    parser.add_argument("--xhs-page", type=int, default=1, help="Xiaohongshu search page")
    parser.add_argument("--zhihu-limit", type=int, default=10, help="Zhihu result limit per endpoint")
    parser.add_argument(
        "--platforms",
        default="xiaohongshu,zhihu",
        help="Comma-separated platforms to collect: xiaohongshu,zhihu",
    )

    # Stage-2 controls
    parser.add_argument(
        "--enable-stage2-comments",
        action="store_true",
        help="Enable stage-2 comment collection for Xiaohongshu notes",
    )
    parser.add_argument(
        "--max-notes-per-keyword",
        type=int,
        default=20,
        help="Max Xiaohongshu notes to use for stage-2 comments per keyword",
    )
    parser.add_argument(
        "--max-top-comments-per-note",
        type=int,
        default=20,
        help="Max top-level comments fetched per note (best effort)",
    )
    parser.add_argument(
        "--max-sub-comments-per-top-comment",
        type=int,
        default=10,
        help="Reserved: max sub-comment requests per top comment, set 0 to disable sub-comment calls",
    )
    return parser.parse_args()


def _parse_platforms(raw: str) -> Set[str]:
    allowed = {"xiaohongshu", "zhihu"}
    values = {p.strip().lower() for p in raw.split(",") if p.strip()}
    if not values:
        raise ValueError("No platforms provided.")
    unknown = values - allowed
    if unknown:
        raise ValueError("Unsupported platform(s): {}".format(", ".join(sorted(unknown))))
    return values


def _nested_get(data: Any, keys: List[str], default: Any = None) -> Any:
    cur = data
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


def _extract_xhs_note_ids(search_response: Dict[str, Any], max_notes: int) -> List[str]:
    note_ids: List[str] = []
    items = _nested_get(search_response, ["data", "data", "items"], default=[])
    if not isinstance(items, list):
        items = _nested_get(search_response, ["data", "data", "data", "items"], default=[])
    if not isinstance(items, list):
        return note_ids

    seen: Set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        note = item.get("note", {})
        if not isinstance(note, dict):
            continue
        note_id = note.get("id")
        if not note_id:
            continue
        note_id_str = str(note_id)
        if note_id_str in seen:
            continue
        seen.add(note_id_str)
        note_ids.append(note_id_str)
        if len(note_ids) >= max_notes:
            break
    return note_ids


def _to_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _comment_has_sub_hint(comment: Dict[str, Any]) -> bool:
    numeric_hints = [
        comment.get("sub_comment_count"),
        comment.get("sub_comments_count"),
        comment.get("reply_count"),
    ]
    if any(_to_int(v) > 0 for v in numeric_hints):
        return True

    sub_comments = comment.get("sub_comments")
    if isinstance(sub_comments, list) and len(sub_comments) > 0:
        return True

    cursor = comment.get("sub_comment_cursor")
    if cursor not in (None, "", "0"):
        return True

    return False


def _extract_xhs_top_comments(comment_response: Dict[str, Any], max_comments: int) -> List[Tuple[str, bool]]:
    comments = _nested_get(comment_response, ["data", "data", "comments"], default=[])
    if not isinstance(comments, list):
        comments = _nested_get(comment_response, ["data", "data", "data", "comments"], default=[])
    if not isinstance(comments, list):
        return []

    result: List[Tuple[str, bool]] = []
    seen: Set[str] = set()
    for comment in comments:
        if not isinstance(comment, dict):
            continue
        cid = comment.get("id") or comment.get("comment_id")
        if not cid:
            continue
        cid_str = str(cid)
        if cid_str in seen:
            continue
        seen.add(cid_str)
        result.append((cid_str, _comment_has_sub_hint(comment)))
        if len(result) >= max_comments:
            break
    return result


def _extract_error_message(resp_data: Any) -> str:
    if not isinstance(resp_data, dict):
        return ""
    detail = resp_data.get("detail")
    if isinstance(detail, dict):
        return str(detail.get("message_zh") or detail.get("message") or "")
    return str(resp_data.get("message_zh") or resp_data.get("message") or "")


def _classify_response(stage: str, response: Dict[str, Any]) -> str:
    if response.get("ok"):
        return "success"
    status_code = response.get("status_code")
    if stage in {"comment_sub", "comment_sub_fallback"} and status_code == 404:
        return "unavailable"
    return "hard_fail"


def _make_record(
    stage: str,
    platform: str,
    endpoint: str,
    keyword: str,
    params: Dict[str, Any],
    response: Dict[str, Any],
    collected_at: str,
    note_id: Optional[str] = None,
    comment_id: Optional[str] = None,
) -> Dict[str, Any]:
    record: Dict[str, Any] = {
        "stage": stage,
        "collected_at": collected_at,
        "platform": platform,
        "endpoint": endpoint,
        "keyword": keyword,
        "params": params,
        "response": response,
        "result_type": _classify_response(stage, response),
    }
    if note_id is not None:
        record["note_id"] = note_id
    if comment_id is not None:
        record["comment_id"] = comment_id
    return record


def _is_balance_depleted(response: Dict[str, Any]) -> bool:
    return response.get("status_code") == 402


def collect_search_for_keyword(
    client: TikHubClient,
    keyword: str,
    xhs_page: int,
    zhihu_limit: int,
    platforms: Set[str],
) -> Tuple[List[Dict[str, Any]], List[str], Optional[str]]:
    ts = datetime.now(timezone.utc).isoformat()
    records: List[Dict[str, Any]] = []
    xhs_note_ids: List[str] = []

    calls: List[Tuple[str, str, Dict[str, Any]]] = []
    if "xiaohongshu" in platforms:
        calls.append(("xiaohongshu", XHS_SEARCH_ENDPOINT, {"keyword": keyword, "page": xhs_page}))
    if "zhihu" in platforms:
        calls.extend(
            [
                (
                    "zhihu",
                    ZHIHU_ARTICLE_ENDPOINT,
                    {"keyword": keyword, "limit": str(zhihu_limit), "offset": "0"},
                ),
                (
                    "zhihu",
                    ZHIHU_TOPIC_ENDPOINT,
                    {"keyword": keyword, "limit": str(zhihu_limit), "offset": "0"},
                ),
            ]
        )

    for platform, endpoint, params in calls:
        resp = client.get(endpoint, params=params)
        records.append(
            _make_record(
                stage="search",
                platform=platform,
                endpoint=endpoint,
                keyword=keyword,
                params=params,
                response=resp,
                collected_at=ts,
            )
        )

        if platform == "xiaohongshu" and endpoint == XHS_SEARCH_ENDPOINT and resp.get("ok"):
            xhs_note_ids = _extract_xhs_note_ids(resp.get("data", {}), max_notes=1000)

        if _is_balance_depleted(resp):
            msg = _extract_error_message(resp.get("data"))
            return records, xhs_note_ids, msg or "Balance depleted"

    return records, xhs_note_ids, None


def collect_xhs_comments_for_keyword(
    client: TikHubClient,
    keyword: str,
    note_ids: List[str],
    max_notes_per_keyword: int,
    max_top_comments_per_note: int,
    max_sub_comments_per_top_comment: int,
) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    ts = datetime.now(timezone.utc).isoformat()
    records: List[Dict[str, Any]] = []

    for note_id in note_ids[:max_notes_per_keyword]:
        top_comment_params = {"note_id": note_id}
        top_comment_resp = client.get(XHS_COMMENT_ENDPOINT, params=top_comment_params)
        records.append(
            _make_record(
                stage="comment_top",
                platform="xiaohongshu",
                endpoint=XHS_COMMENT_ENDPOINT,
                keyword=keyword,
                params=top_comment_params,
                response=top_comment_resp,
                collected_at=ts,
                note_id=note_id,
            )
        )

        if _is_balance_depleted(top_comment_resp):
            msg = _extract_error_message(top_comment_resp.get("data"))
            return records, msg or "Balance depleted"

        if not top_comment_resp.get("ok"):
            continue

        top_comments = _extract_xhs_top_comments(
            top_comment_resp.get("data", {}),
            max_comments=max_top_comments_per_note,
        )

        if max_sub_comments_per_top_comment <= 0:
            continue

        for top_comment_id, has_sub_hint in top_comments:
            if not has_sub_hint:
                continue

            sub_comment_params = {
                "note_id": note_id,
                "comment_id": top_comment_id,
            }
            sub_comment_resp = client.get(XHS_SUB_COMMENT_ENDPOINT, params=sub_comment_params)
            records.append(
                _make_record(
                    stage="comment_sub",
                    platform="xiaohongshu",
                    endpoint=XHS_SUB_COMMENT_ENDPOINT,
                    keyword=keyword,
                    params=sub_comment_params,
                    response=sub_comment_resp,
                    collected_at=ts,
                    note_id=note_id,
                    comment_id=top_comment_id,
                )
            )

            if _is_balance_depleted(sub_comment_resp):
                msg = _extract_error_message(sub_comment_resp.get("data"))
                return records, msg or "Balance depleted"

            # Fallback: if app_v2 sub-comment route unavailable, try web_v2 fallback route.
            if sub_comment_resp.get("status_code") == 404:
                fallback_resp = client.get(XHS_SUB_COMMENT_FALLBACK_ENDPOINT, params=sub_comment_params)
                records.append(
                    _make_record(
                        stage="comment_sub_fallback",
                        platform="xiaohongshu",
                        endpoint=XHS_SUB_COMMENT_FALLBACK_ENDPOINT,
                        keyword=keyword,
                        params=sub_comment_params,
                        response=fallback_resp,
                        collected_at=ts,
                        note_id=note_id,
                        comment_id=top_comment_id,
                    )
                )

                if _is_balance_depleted(fallback_resp):
                    msg = _extract_error_message(fallback_resp.get("data"))
                    return records, msg or "Balance depleted"

    return records, None


def _summarize_stats(records: List[Dict[str, Any]]) -> str:
    stage_stats: Dict[str, int] = defaultdict(int)
    platform_stats: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    result_stats: Dict[str, int] = defaultdict(int)

    for item in records:
        stage = str(item.get("stage", "unknown"))
        platform = str(item.get("platform", "unknown"))
        result_type = str(item.get("result_type", "unknown"))
        stage_stats[stage] += 1
        platform_stats[platform][result_type] += 1
        result_stats[result_type] += 1

    stage_summary = " ".join(
        "{}={}".format(stage, count)
        for stage, count in sorted(stage_stats.items())
    )
    platform_summary = " ".join(
        "{}(success={},unavailable={},hard_fail={})".format(
            platform,
            stat.get("success", 0),
            stat.get("unavailable", 0),
            stat.get("hard_fail", 0),
        )
        for platform, stat in sorted(platform_stats.items())
    )
    result_summary = " ".join(
        "{}={}".format(k, v)
        for k, v in sorted(result_stats.items())
    )

    return "{} {} {}".format(platform_summary, stage_summary, result_summary).strip()


def main() -> int:
    args = parse_args()
    platforms = _parse_platforms(args.platforms)

    config = load_config()
    client = TikHubClient(config)

    keyword_path = Path(args.keywords)
    output_dir = Path(args.output_dir)

    keywords = load_keywords(keyword_path, limit=args.limit_keywords)
    if not keywords:
        raise RuntimeError("No enabled keywords found. Check your CSV file.")

    search_records: List[Dict[str, Any]] = []
    comment_records: List[Dict[str, Any]] = []
    stopped_due_to_balance = False
    balance_message = ""

    for keyword in keywords:
        stage1_records, xhs_note_ids, depleted_msg = collect_search_for_keyword(
            client=client,
            keyword=keyword,
            xhs_page=args.xhs_page,
            zhihu_limit=args.zhihu_limit,
            platforms=platforms,
        )
        search_records.extend(stage1_records)

        if depleted_msg:
            stopped_due_to_balance = True
            balance_message = depleted_msg
            break

        if args.enable_stage2_comments and "xiaohongshu" in platforms and xhs_note_ids:
            stage2_records, depleted_msg = collect_xhs_comments_for_keyword(
                client=client,
                keyword=keyword,
                note_ids=xhs_note_ids,
                max_notes_per_keyword=args.max_notes_per_keyword,
                max_top_comments_per_note=args.max_top_comments_per_note,
                max_sub_comments_per_top_comment=args.max_sub_comments_per_top_comment,
            )
            comment_records.extend(stage2_records)

            if depleted_msg:
                stopped_due_to_balance = True
                balance_message = depleted_msg
                break

    all_records = search_records + comment_records
    output_path = build_output_path(output_dir, project=args.project)
    written = write_jsonl(output_path, all_records)

    summary = _summarize_stats(all_records)
    extra = ""
    if stopped_due_to_balance:
        extra = " stopped_due_to_balance=true balance_message={}".format(balance_message)

    print(
        "keywords={} search_records={} comment_records={} records={} output={} {}{}".format(
            len(keywords),
            len(search_records),
            len(comment_records),
            written,
            output_path,
            summary,
            extra,
        ).strip()
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
