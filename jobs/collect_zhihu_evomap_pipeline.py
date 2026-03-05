#!/usr/bin/env python3
import argparse
import html
import json
import re
import sys
from collections import defaultdict
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.config import load_config
from collector.path_manager import build_artifact_path, ensure_project_layout, now_run_id
from collector.run_index import append_run_record
from collector.storage import write_jsonl
from collector.tikhub_client import TikHubClient


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Zhihu pipeline for one keyword (search->detail->comments).")
    p.add_argument("--project", default="evomap", help="Project name")
    p.add_argument("--keyword", default="evomap", help="Keyword")
    p.add_argument("--platform", default="zhihu", help="Platform tag")
    p.add_argument("--search-limit", type=int, default=30, help="Search page size")
    p.add_argument("--max-question-pages", type=int, default=2, help="Max pages for question answers")
    p.add_argument("--max-comment-pages", type=int, default=3, help="Max pages for answer comments")
    p.add_argument("--max-sub-comment-pages", type=int, default=2, help="Max pages for sub comments")
    p.add_argument("--max-comment-depth", type=int, default=4, help="Max comment tree depth (>=2 enables recursive sub comments)")
    p.add_argument("--run-id", default="", help="Run id override")
    return p.parse_args()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_int(v: Any, default: int = 0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _html_to_text(value: Any) -> str:
    s = str(value or "")
    if not s:
        return ""
    # Keep anchor text while exposing target URL for manual validation.
    s = re.sub(
        r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
        lambda m: f"{m.group(2)} ({m.group(1)})",
        s,
        flags=re.IGNORECASE | re.DOTALL,
    )
    s = re.sub(r"<br\\s*/?>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r"</(p|div|h[1-6]|li|blockquote)>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", "", s, flags=re.DOTALL)
    s = html.unescape(s)
    s = s.replace("\r", "\n")
    s = re.sub(r"\n{3,}", "\n\n", s)
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()


def _request_id(resp: Dict[str, Any]) -> str:
    data = resp.get("data")
    if isinstance(data, dict):
        return str(data.get("request_id") or "")
    return ""


def _payload(resp: Dict[str, Any]) -> Any:
    data = resp.get("data")
    if isinstance(data, dict):
        return data.get("data")
    return None


def _iter_search_items(payload: Any) -> Iterable[Dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    data = payload.get("data")
    if not isinstance(data, list):
        return []
    return data


def _extract_search_seeds(items: Iterable[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    articles: Dict[str, Dict[str, Any]] = {}
    answers: Dict[str, Dict[str, Any]] = {}
    for it in items:
        if not isinstance(it, dict):
            continue
        obj = it.get("object") if isinstance(it.get("object"), dict) else {}
        t = str(obj.get("type") or it.get("type") or "").strip()
        if t == "article":
            aid = str(obj.get("id") or "").strip()
            if not aid:
                continue
            articles[aid] = {
                "article_id": aid,
                "title": str(obj.get("title") or obj.get("excerpt_title") or ""),
                "url": str(obj.get("url") or obj.get("share_url") or ""),
                "excerpt": str(obj.get("excerpt") or ""),
            }
        elif t == "answer":
            ans_id = str(obj.get("id") or "").strip()
            if not ans_id:
                continue
            q = obj.get("question") if isinstance(obj.get("question"), dict) else {}
            answers[ans_id] = {
                "answer_id": ans_id,
                "question_id": str(q.get("id") or "").strip(),
                "question_title": str(q.get("name") or ""),
                "url": str(obj.get("url") or ""),
                "excerpt": str(obj.get("excerpt") or ""),
                "comment_count_hint": _safe_int(obj.get("comment_count"), 0),
            }
    return list(articles.values()), list(answers.values())


def _extract_answer_from_target(target: Dict[str, Any]) -> Dict[str, Any]:
    q = target.get("question") if isinstance(target.get("question"), dict) else {}
    content_html = str(target.get("content") or "")
    excerpt_raw = str(target.get("excerpt") or "")
    content = _html_to_text(content_html)
    excerpt = _html_to_text(excerpt_raw)
    return {
        "answer_id": str(target.get("id") or ""),
        "question_id": str(q.get("id") or ""),
        "question_title": str(q.get("name") or ""),
        "title": str(target.get("title") or q.get("name") or ""),
        "content_full": content,
        "content_html": content_html,
        "excerpt": excerpt,
        "content_len": len(content),
        "excerpt_len": len(excerpt),
        "content_need_truncated": bool(target.get("content_need_truncated")),
        "comment_count": _safe_int(target.get("comment_count"), 0),
        "voteup_count": _safe_int(target.get("voteup_count"), 0),
        "created_time": target.get("created_time"),
        "updated_time": target.get("updated_time"),
        "author_id": str((target.get("author") or {}).get("id") or ""),
        "url": str(target.get("url") or ""),
    }


def _extract_article_detail(payload: Any, article_id: str) -> Dict[str, Any]:
    p = payload if isinstance(payload, dict) else {}
    content_html = str(p.get("content") or "")
    excerpt_raw = str(p.get("excerpt") or "")
    content = _html_to_text(content_html)
    excerpt = _html_to_text(excerpt_raw)
    author = p.get("author") if isinstance(p.get("author"), dict) else {}
    return {
        "article_id": article_id,
        "title": str(p.get("title") or ""),
        "content_full": content,
        "content_html": content_html,
        "excerpt": excerpt,
        "content_len": len(content),
        "excerpt_len": len(excerpt),
        "content_need_truncated": bool(p.get("content_need_truncated")),
        "comment_count": _safe_int(p.get("comment_count"), 0),
        "voteup_count": _safe_int(p.get("voteup_count"), 0),
        "created_time": p.get("created"),
        "updated_time": p.get("updated"),
        "author_id": str(author.get("id") or ""),
        "url": str(p.get("url") or ""),
    }


def _extract_comments(payload: Any) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    p = payload if isinstance(payload, dict) else {}
    arr = p.get("data")
    if not isinstance(arr, list):
        arr = []
    paging = p.get("paging") if isinstance(p.get("paging"), dict) else {}
    out: List[Dict[str, Any]] = []
    for x in arr:
        if not isinstance(x, dict):
            continue
        author = x.get("author") if isinstance(x.get("author"), dict) else {}
        out.append(
            {
                "comment_id": str(x.get("id") or ""),
                "parent_comment_id": str((x.get("reply_to") or {}).get("id") or "") if isinstance(x.get("reply_to"), dict) else "",
                "content": str(x.get("content") or ""),
                "like_count": _safe_int(x.get("vote_count"), 0),
                "author_id": str(author.get("id") or ""),
                "created_time": x.get("created_time"),
            }
        )
    return out, paging


def _fetch_comment_pages_with_retry(
    call_fn,
    endpoint: str,
    base_params: Dict[str, Any],
    max_pages: int,
) -> Tuple[List[Dict[str, Any]], int, bool]:
    rows: List[Dict[str, Any]] = []
    declared_totals = 0
    empty_with_totals = False
    offset = 0
    page = 0
    order_candidates = [None, "score", "ts"]

    while page < max_pages:
        page_rows: List[Dict[str, Any]] = []
        page_totals = 0
        page_is_end = True

        for order_by in order_candidates:
            params = dict(base_params)
            params["offset"] = offset
            params["limit"] = int(params.get("limit", 20))
            if order_by:
                params["order_by"] = order_by
            resp = call_fn(endpoint, params)
            payload = _payload(resp)
            arr, paging = _extract_comments(payload)
            page_totals = _safe_int((paging or {}).get("totals"), 0)
            page_is_end = bool((paging or {}).get("is_end"))

            if page == 0:
                declared_totals = max(declared_totals, page_totals)
            if arr:
                page_rows = arr
                break

        if page == 0 and declared_totals > 0 and len(page_rows) == 0:
            empty_with_totals = True

        rows.extend(page_rows)
        if page_is_end or len(page_rows) == 0:
            break
        offset += len(page_rows)
        page += 1

    return rows, declared_totals, empty_with_totals


def main() -> int:
    args = parse_args()
    run_id = args.run_id.strip() or now_run_id()
    project = args.project.strip().lower()
    platform = args.platform.strip().lower()
    keyword = args.keyword.strip()

    ensure_project_layout(project)
    client = TikHubClient(load_config())

    raw_requests: List[Dict[str, Any]] = []
    issues: List[str] = []

    def call(path: str, params: Dict[str, Any]) -> Dict[str, Any]:
        resp = client.get(path, params=params)
        raw_requests.append(
            {
                "stage": "request",
                "collected_at": _now_iso(),
                "endpoint": path,
                "params": params,
                "status_code": resp.get("status_code"),
                "ok": resp.get("ok"),
                "request_id": _request_id(resp),
                "response": resp,
            }
        )
        return resp

    # 1) Search seeds.
    search_resp = call(
        "/api/v1/zhihu/web/fetch_article_search_v3",
        {"keyword": keyword, "offset": 0, "limit": args.search_limit},
    )
    search_payload = _payload(search_resp)
    search_items = list(_iter_search_items(search_payload))
    article_seeds, answer_seeds = _extract_search_seeds(search_items)

    # 2) Fetch article details.
    articles: Dict[str, Dict[str, Any]] = {}
    for a in article_seeds:
        article_id = a["article_id"]
        resp = call("/api/v1/zhihu/web/fetch_column_article_detail", {"article_id": article_id})
        det = _extract_article_detail(_payload(resp), article_id=article_id)
        det["seed_excerpt"] = a.get("excerpt", "")
        det["seed_url"] = a.get("url", "")
        det["source"] = "column_detail"
        articles[article_id] = det
        if not det["content_full"]:
            issues.append(f"article_no_content:{article_id}")

    # 3) Fetch answers via question answers (detail-like full content).
    answers: Dict[str, Dict[str, Any]] = {}
    question_to_answers: Dict[str, Set[str]] = defaultdict(set)
    for a in answer_seeds:
        if a.get("question_id"):
            question_to_answers[a["question_id"]].add(a["answer_id"])

    for question_id, seed_answer_ids in question_to_answers.items():
        offset = 0
        page = 0
        while page < args.max_question_pages:
            resp = call(
                "/api/v1/zhihu/web/fetch_question_answers",
                {"question_id": question_id, "offset": offset, "limit": 10},
            )
            payload = _payload(resp)
            p = payload if isinstance(payload, dict) else {}
            data_list = p.get("data")
            if not isinstance(data_list, list):
                data_list = []
            for entry in data_list:
                target = entry.get("target") if isinstance(entry, dict) and isinstance(entry.get("target"), dict) else {}
                if not target:
                    continue
                item = _extract_answer_from_target(target)
                if not item.get("answer_id"):
                    continue
                # prioritize full content version
                cur = answers.get(item["answer_id"])
                if cur is None or item["content_len"] > cur.get("content_len", 0):
                    answers[item["answer_id"]] = item

            paging = p.get("paging") if isinstance(p.get("paging"), dict) else {}
            is_end = bool(paging.get("is_end"))
            if is_end or len(data_list) == 0:
                break
            offset += len(data_list)
            page += 1

    # Ensure all seeded answers present (fallback to search excerpt if missing).
    missing_answer_content = 0
    for a in answer_seeds:
        aid = a["answer_id"]
        if aid not in answers:
            missing_answer_content += 1
            answers[aid] = {
                "answer_id": aid,
                "question_id": a.get("question_id", ""),
                "question_title": a.get("question_title", ""),
                "title": a.get("question_title", ""),
                "content_full": "",  # keep empty to prevent excerpt-as-body bug
                "excerpt": a.get("excerpt", ""),
                "content_len": 0,
                "excerpt_len": len(str(a.get("excerpt", ""))),
                "content_need_truncated": None,
                "comment_count": a.get("comment_count_hint", 0),
                "voteup_count": 0,
                "created_time": None,
                "updated_time": None,
                "author_id": "",
                "url": a.get("url", ""),
                "source": "seed_only_missing_detail",
            }
            issues.append(f"answer_no_content:{aid}")
        else:
            answers[aid]["source"] = "question_answers"

    # 4) Comments for answers.
    comments: Dict[str, Dict[str, Any]] = {}
    sub_comments: Dict[str, Dict[str, Any]] = {}
    declared_comment_total = 0
    fetched_comment_total = 0
    fetched_sub_comment_total = 0
    comment_visibility_anomalies = 0
    max_depth_observed = 0

    for aid in answers.keys():
        # top comments
        top_rows, top_totals, top_empty_with_totals = _fetch_comment_pages_with_retry(
            call,
            "/api/v1/zhihu/web/fetch_comment_v5",
            {"answer_id": aid, "limit": 20},
            max_pages=max(1, args.max_comment_pages),
        )
        declared_comment_total += max(0, top_totals)
        if top_empty_with_totals:
            comment_visibility_anomalies += 1
            issues.append(f"comment_visible_but_empty:answer_id={aid}:totals={top_totals}")

        depth_map: Dict[str, int] = {}
        queue: deque[Tuple[str, int]] = deque()
        fetched_comment_total += len(top_rows)
        for c in top_rows:
            cid = c["comment_id"]
            if not cid:
                continue
            c["answer_id"] = aid
            c["depth"] = 1
            comments[cid] = c
            depth_map[cid] = 1
            max_depth_observed = max(max_depth_observed, 1)
            queue.append((cid, 1))

        # recursive sub comments
        fetched_parent_ids: Set[str] = set()
        while queue:
            parent_id, parent_depth = queue.popleft()
            if parent_id in fetched_parent_ids:
                continue
            fetched_parent_ids.add(parent_id)
            if parent_depth >= max(2, args.max_comment_depth):
                continue

            child_rows, _, _ = _fetch_comment_pages_with_retry(
                call,
                "/api/v1/zhihu/web/fetch_sub_comment_v5",
                {"comment_id": parent_id, "limit": 20},
                max_pages=max(1, args.max_sub_comment_pages),
            )
            child_depth = parent_depth + 1
            fetched_sub_comment_total += len(child_rows)
            for sc in child_rows:
                scid = sc["comment_id"]
                if not scid:
                    continue
                sc["answer_id"] = aid
                if not sc.get("parent_comment_id"):
                    sc["parent_comment_id"] = parent_id
                sc["depth"] = child_depth
                sub_comments[scid] = sc
                if scid not in depth_map:
                    depth_map[scid] = child_depth
                    max_depth_observed = max(max_depth_observed, child_depth)
                    queue.append((scid, child_depth))

    # 5) Build output artifacts.
    content_rows: List[Dict[str, Any]] = []
    for a in articles.values():
        content_rows.append(
            {
                "entity_type": "article",
                "platform": platform,
                "content_id": a["article_id"],
                "title": a.get("title", ""),
                "content_full": a.get("content_full", ""),
                "content_html": a.get("content_html", ""),
                "excerpt": a.get("excerpt", ""),
                "content_len": a.get("content_len", 0),
                "excerpt_len": a.get("excerpt_len", 0),
                "content_need_truncated": a.get("content_need_truncated"),
                "url": a.get("url", ""),
                "author_id": a.get("author_id", ""),
                "comment_count": a.get("comment_count", 0),
                "voteup_count": a.get("voteup_count", 0),
                "source": a.get("source", ""),
            }
        )
    for a in answers.values():
        content_rows.append(
            {
                "entity_type": "answer",
                "platform": platform,
                "content_id": a["answer_id"],
                "question_id": a.get("question_id", ""),
                "title": a.get("title", ""),
                "content_full": a.get("content_full", ""),
                "content_html": a.get("content_html", ""),
                "excerpt": a.get("excerpt", ""),
                "content_len": a.get("content_len", 0),
                "excerpt_len": a.get("excerpt_len", 0),
                "content_need_truncated": a.get("content_need_truncated"),
                "url": a.get("url", ""),
                "author_id": a.get("author_id", ""),
                "comment_count": a.get("comment_count", 0),
                "voteup_count": a.get("voteup_count", 0),
                "source": a.get("source", ""),
            }
        )

    comment_rows = []
    for c in comments.values():
        comment_rows.append(
            {
                "entity_type": "comment",
                "platform": platform,
                "comment_id": c.get("comment_id", ""),
                "answer_id": c.get("answer_id", ""),
                "parent_comment_id": c.get("parent_comment_id", ""),
                "comment_text": c.get("content", ""),
                "like_count": c.get("like_count", 0),
                "depth": int(c.get("depth", 1)),
            }
        )
    for c in sub_comments.values():
        depth = int(c.get("depth", 2))
        comment_rows.append(
            {
                "entity_type": "sub_comment" if depth == 2 else "deep_comment",
                "platform": platform,
                "comment_id": c.get("comment_id", ""),
                "answer_id": c.get("answer_id", ""),
                "parent_comment_id": c.get("parent_comment_id", ""),
                "comment_text": c.get("content", ""),
                "like_count": c.get("like_count", 0),
                "depth": depth,
            }
        )

    raw_path = build_artifact_path(project, platform, "collect_pipeline", "raw", run_id, "jsonl")
    write_jsonl(raw_path, raw_requests)

    normalized_content_path = build_artifact_path(project, platform, "content", "normalized", run_id, "jsonl")
    write_jsonl(normalized_content_path, content_rows)

    normalized_comment_path = build_artifact_path(project, platform, "comment", "normalized", run_id, "jsonl")
    write_jsonl(normalized_comment_path, comment_rows)

    summary = {
        "run_id": run_id,
        "project": project,
        "keyword": keyword,
        "platform": platform,
        "generated_at": _now_iso(),
        "seed": {
            "search_items": len(search_items),
            "article_seeds": len(article_seeds),
            "answer_seeds": len(answer_seeds),
        },
        "content": {
            "articles_total": len(articles),
            "articles_with_full_content": sum(1 for x in articles.values() if bool(x.get("content_full"))),
            "answers_total": len(answers),
            "answers_with_full_content": sum(1 for x in answers.values() if bool(x.get("content_full"))),
            "answers_missing_full_content": missing_answer_content,
            "suspicious_truncation_rows": sum(
                1
                for row in content_rows
                if row.get("content_len", 0) > 0 and row.get("excerpt_len", 0) > 0 and row.get("content_len", 0) <= int(row.get("excerpt_len", 0) * 1.2)
            ),
        },
        "comments": {
            "declared_comment_total": declared_comment_total,
            "fetched_comment_total": fetched_comment_total,
            "fetched_sub_comment_total": fetched_sub_comment_total,
            "comment_visibility_anomalies": comment_visibility_anomalies,
            "max_depth_observed": max_depth_observed,
        },
        "request_stats": {
            "request_total": len(raw_requests),
            "failed_http_count": sum(1 for r in raw_requests if not r.get("ok")),
        },
        "issues": issues,
        "artifacts": {
            "raw_jsonl": str(raw_path),
            "content_jsonl": str(normalized_content_path),
            "comment_jsonl": str(normalized_comment_path),
        },
    }

    summary_path = build_artifact_path(project, platform, "collect_pipeline", "review", run_id, "json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    report_lines = [
        "# Zhihu 采集报告（evomap）",
        "",
        f"- run_id: `{run_id}`",
        f"- keyword: `{keyword}`",
        f"- search_items: {summary['seed']['search_items']}",
        f"- article_seeds: {summary['seed']['article_seeds']}",
        f"- answer_seeds: {summary['seed']['answer_seeds']}",
        "",
        "## 正文完整性",
        f"- articles_with_full_content: {summary['content']['articles_with_full_content']}/{summary['content']['articles_total']}",
        f"- answers_with_full_content: {summary['content']['answers_with_full_content']}/{summary['content']['answers_total']}",
        f"- answers_missing_full_content: {summary['content']['answers_missing_full_content']}",
        f"- suspicious_truncation_rows: {summary['content']['suspicious_truncation_rows']}",
        "",
        "## 评论完整性",
        f"- declared_comment_total: {summary['comments']['declared_comment_total']}",
        f"- fetched_comment_total: {summary['comments']['fetched_comment_total']}",
        f"- fetched_sub_comment_total: {summary['comments']['fetched_sub_comment_total']}",
        f"- comment_visibility_anomalies: {summary['comments']['comment_visibility_anomalies']}",
        f"- max_depth_observed: {summary['comments']['max_depth_observed']}",
        "",
        "## 异常项",
    ]
    if issues:
        for i, issue in enumerate(issues, start=1):
            report_lines.append(f"{i}. {issue}")
    else:
        report_lines.append("- 无")
    report_lines.extend(
        [
            "",
            "## 产物路径",
            f"- raw_jsonl: `{raw_path}`",
            f"- content_jsonl: `{normalized_content_path}`",
            f"- comment_jsonl: `{normalized_comment_path}`",
            f"- summary_json: `{summary_path}`",
        ]
    )
    report_path = build_artifact_path(project, platform, "collect_pipeline", "review", run_id, "md")
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    append_run_record(
        project=project,
        record={
            "run_id": run_id,
            "task": "collect_zhihu_evomap_pipeline",
            "status": "success",
            "platform": platform,
            "keyword": keyword,
            "summary": {
                "article_seeds": len(article_seeds),
                "answer_seeds": len(answer_seeds),
                "answers_missing_full_content": missing_answer_content,
                "declared_comment_total": declared_comment_total,
                "fetched_comment_total": fetched_comment_total,
                "fetched_sub_comment_total": fetched_sub_comment_total,
                "comment_visibility_anomalies": comment_visibility_anomalies,
            },
            "artifacts": {
                "raw_jsonl": str(raw_path),
                "content_jsonl": str(normalized_content_path),
                "comment_jsonl": str(normalized_comment_path),
                "summary_json": str(summary_path),
                "report_md": str(report_path),
            },
        },
    )

    print(
        f"run_id={run_id} article_seeds={len(article_seeds)} answer_seeds={len(answer_seeds)} "
        f"content_rows={len(content_rows)} comment_rows={len(comment_rows)} report={report_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
