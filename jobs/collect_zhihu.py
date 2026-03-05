#!/usr/bin/env python3
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.justoneapi_config import load_justoneapi_config
from collector.keyword_loader import load_keywords
from collector.storage import build_output_path, write_jsonl
from collector.zhihu_justoneapi_client import ZhihuJustOneApiClient


SEARCH_ENDPOINT = "/api/zhihu/search/v1"
ANSWER_LIST_ENDPOINT = "/api/zhihu/get-answer-list/v1"
COLUMN_ARTICLE_LIST_ENDPOINT = "/api/zhihu/get-column-article-list/v1"
COLUMN_ARTICLE_DETAIL_ENDPOINT = "/api/zhihu/get-column-article-detail/v1"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Zhihu collector based on JustOneAPI")
    parser.add_argument("--project", default="evomap", help="Project name")
    parser.add_argument("--output-dir", default="data/raw", help="Output directory for JSONL files")

    sub = parser.add_subparsers(dest="mode", required=True)

    p_search = sub.add_parser("search", help="Search Zhihu by keyword")
    p_search.add_argument("--keyword", help="Single keyword for search")
    p_search.add_argument("--keywords", default="config/keywords_seed.csv", help="Keyword CSV path")
    p_search.add_argument("--limit-keywords", type=int, default=20, help="How many keywords to collect")
    p_search.add_argument("--offset", type=int, default=0, help="Search offset")

    p_answer = sub.add_parser("answer-list", help="Get answer list by question ID")
    p_answer.add_argument("--question-id", required=True, help="Zhihu question ID")
    p_answer.add_argument("--offset", default="0", help="Offset")
    p_answer.add_argument("--order", default="_updated", choices=["_default", "_updated"], help="Sort order")
    p_answer.add_argument("--cursor", default="", help="Cursor from previous page")
    p_answer.add_argument("--session-id", default="", help="Session ID from previous page")

    p_col_list = sub.add_parser("column-article-list", help="Get column article list")
    p_col_list.add_argument("--column-id", required=True, help="Zhihu column ID")
    p_col_list.add_argument("--offset", type=int, default=0, help="Offset")

    p_col_detail = sub.add_parser("column-article-detail", help="Get column article detail")
    p_col_detail.add_argument("--id", required=True, help="Zhihu article ID")

    return parser.parse_args()


def _record(
    stage: str,
    endpoint: str,
    params: Dict[str, Any],
    response: Dict[str, Any],
    keyword: str = "",
) -> Dict[str, Any]:
    return {
        "stage": stage,
        "platform": "zhihu",
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "endpoint": endpoint,
        "keyword": keyword,
        "params": params,
        "response": response,
    }


def _search_mode(args: argparse.Namespace, client: ZhihuJustOneApiClient) -> List[Dict[str, Any]]:
    keywords: List[str]
    if args.keyword:
        keywords = [args.keyword]
    else:
        keywords = load_keywords(Path(args.keywords), limit=args.limit_keywords)

    records: List[Dict[str, Any]] = []
    for keyword in keywords:
        params = {
            "keyword": keyword,
            "offset": args.offset,
        }
        response = client.get(SEARCH_ENDPOINT, params=params)
        records.append(_record("zhihu_search", SEARCH_ENDPOINT, params, response, keyword=keyword))
    return records


def _answer_list_mode(args: argparse.Namespace, client: ZhihuJustOneApiClient) -> List[Dict[str, Any]]:
    params: Dict[str, Any] = {
        "questionId": args.question_id,
        "offset": args.offset,
        "order": args.order,
    }
    if args.cursor:
        params["cursor"] = args.cursor
    if args.session_id:
        params["sessionId"] = args.session_id

    response = client.get(ANSWER_LIST_ENDPOINT, params=params)
    return [_record("zhihu_answer_list", ANSWER_LIST_ENDPOINT, params, response)]


def _column_article_list_mode(args: argparse.Namespace, client: ZhihuJustOneApiClient) -> List[Dict[str, Any]]:
    params = {
        "columnId": args.column_id,
        "offset": args.offset,
    }
    response = client.get(COLUMN_ARTICLE_LIST_ENDPOINT, params=params)
    return [_record("zhihu_column_article_list", COLUMN_ARTICLE_LIST_ENDPOINT, params, response)]


def _column_article_detail_mode(args: argparse.Namespace, client: ZhihuJustOneApiClient) -> List[Dict[str, Any]]:
    params = {"id": args.id}
    response = client.get(COLUMN_ARTICLE_DETAIL_ENDPOINT, params=params)
    return [_record("zhihu_column_article_detail", COLUMN_ARTICLE_DETAIL_ENDPOINT, params, response)]


def main() -> int:
    args = parse_args()
    config = load_justoneapi_config()
    client = ZhihuJustOneApiClient(config)

    if args.mode == "search":
        records = _search_mode(args, client)
    elif args.mode == "answer-list":
        records = _answer_list_mode(args, client)
    elif args.mode == "column-article-list":
        records = _column_article_list_mode(args, client)
    elif args.mode == "column-article-detail":
        records = _column_article_detail_mode(args, client)
    else:
        raise RuntimeError("Unsupported mode: {}".format(args.mode))

    output_path = build_output_path(Path(args.output_dir), project=args.project)
    written = write_jsonl(output_path, records)

    ok = sum(1 for r in records if r.get("response", {}).get("ok"))
    fail = written - ok
    print("mode={} records={} ok={} fail={} output={}".format(args.mode, written, ok, fail, output_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
