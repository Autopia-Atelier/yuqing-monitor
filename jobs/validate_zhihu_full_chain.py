#!/usr/bin/env python3
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.config import load_config
from collector.tikhub_client import TikHubClient


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Validate Zhihu TikHub endpoints and output full error list.")
    p.add_argument("--project", default="evomap", help="Project name")
    p.add_argument("--keyword", default="evomap", help="Search keyword")
    p.add_argument("--limit", type=int, default=20, help="Search limit")
    return p.parse_args()


def now_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _msg(data: Any) -> str:
    if not isinstance(data, dict):
        return ""
    detail = data.get("detail")
    if isinstance(detail, dict):
        return str(detail.get("message_zh") or detail.get("message") or "")
    return str(data.get("message_zh") or data.get("message") or "")


def _request_id(data: Any) -> str:
    if not isinstance(data, dict):
        return ""
    return str(data.get("request_id") or "")


def _payload(data: Any) -> Any:
    if not isinstance(data, dict):
        return None
    return data.get("data")


def _post(
    base_url: str,
    token: str,
    path: str,
    params: Optional[Dict[str, Any]] = None,
    body: Optional[Dict[str, Any]] = None,
    timeout: int = 15,
) -> Dict[str, Any]:
    url = f"{base_url.rstrip('/')}{path}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "yuqing-monitor/0.1",
    }
    try:
        resp = requests.post(url, params=params or {}, json=body or {}, headers=headers, timeout=timeout)
        try:
            data = resp.json()
        except ValueError:
            data = {"raw_text": resp.text}
        return {"ok": resp.ok, "status_code": resp.status_code, "data": data, "url": resp.url}
    except Exception as e:
        return {"ok": False, "status_code": None, "error": str(e), "url": url}


def main() -> int:
    args = parse_args()
    cfg = load_config()
    client = TikHubClient(cfg)
    run_id = now_run_id()
    day = run_id.split("_")[0]

    base_dir = Path(f"data/projects/{args.project}")
    raw_dir = base_dir / "raw" / "zhihu" / "api_validation" / day
    review_dir = base_dir / "review" / "zhihu" / "api_validation" / day
    raw_dir.mkdir(parents=True, exist_ok=True)
    review_dir.mkdir(parents=True, exist_ok=True)

    results: List[Dict[str, Any]] = []
    blocked: List[Dict[str, Any]] = []

    def call_get(path: str, params: Dict[str, Any]) -> Dict[str, Any]:
        r = client.get(path, params=params)
        row = {
            "method": "GET",
            "endpoint": path,
            "params": params,
            "ok": bool(r.get("ok")),
            "status_code": r.get("status_code"),
            "request_id": _request_id(r.get("data")),
            "message": _msg(r.get("data")),
            "response": r,
        }
        results.append(row)
        return row

    def call_post(path: str, params: Dict[str, Any], body: Dict[str, Any]) -> Dict[str, Any]:
        r = _post(cfg.base_url, cfg.token, path, params=params, body=body, timeout=cfg.timeout)
        row = {
            "method": "POST",
            "endpoint": path,
            "params": params,
            "body": body,
            "ok": bool(r.get("ok")),
            "status_code": r.get("status_code"),
            "request_id": _request_id(r.get("data")),
            "message": _msg(r.get("data")),
            "response": r,
        }
        results.append(row)
        return row

    # 1) Search and seed ids.
    search = call_get(
        "/api/v1/zhihu/web/fetch_article_search_v3",
        {"keyword": args.keyword, "offset": 0, "limit": args.limit},
    )

    answer_id = ""
    article_id = ""
    question_id = ""
    payload = _payload(search.get("response", {}).get("data"))
    items = []
    if isinstance(payload, dict):
        d = payload.get("data")
        if isinstance(d, list):
            items = d
    for it in items:
        if not isinstance(it, dict):
            continue
        obj = it.get("object") if isinstance(it.get("object"), dict) else {}
        t = str(obj.get("type") or it.get("type") or "")
        if t == "answer" and not answer_id:
            answer_id = str(obj.get("id") or "")
            q = obj.get("question") if isinstance(obj.get("question"), dict) else {}
            question_id = str(q.get("id") or "")
        if t == "article" and not article_id:
            article_id = str(obj.get("id") or "")

    # 2) Search family.
    call_get("/api/v1/zhihu/web/fetch_topic_search_v3", {"keyword": args.keyword, "offset": 0, "limit": 20})
    call_get("/api/v1/zhihu/web/fetch_video_search_v3", {"keyword": args.keyword, "offset": 0, "limit": 20})
    call_get("/api/v1/zhihu/web/fetch_user_search_v3", {"keyword": args.keyword, "offset": 0, "limit": 20})
    call_get("/api/v1/zhihu/web/fetch_column_search_v3", {"keyword": args.keyword, "offset": 0, "limit": 20})
    call_get("/api/v1/zhihu/web/fetch_ebook_search_v3", {"keyword": args.keyword, "offset": 0, "limit": 20})
    call_get("/api/v1/zhihu/web/fetch_salt_search_v3", {"keyword": args.keyword, "offset": 0, "limit": 20})
    call_post(
        "/api/v1/zhihu/web/fetch_scholar_search_v3",
        {"keyword": args.keyword, "offset": 0, "limit": 20},
        {},
    )

    # 3) Generic endpoints.
    call_get("/api/v1/zhihu/web/fetch_hot_list", {"limit": "20"})
    call_get("/api/v1/zhihu/web/fetch_hot_recommend", {"offset": "0", "page_number": "1"})
    call_get("/api/v1/zhihu/web/fetch_video_list", {"offset": "0", "limit": "20"})
    call_get("/api/v1/zhihu/web/fetch_preset_search", {})
    call_get("/api/v1/zhihu/web/fetch_search_recommend", {})
    call_get("/api/v1/zhihu/web/fetch_search_suggest", {"keyword": args.keyword})
    call_get("/api/v1/zhihu/web/fetch_recommend_followees", {})

    # 4) ID-based endpoints.
    if question_id:
        call_get("/api/v1/zhihu/web/fetch_question_answers", {"question_id": question_id, "offset": 0, "limit": 10})
    else:
        results.append(
            {
                "method": "GET",
                "endpoint": "/api/v1/zhihu/web/fetch_question_answers",
                "params": {"question_id": ""},
                "ok": False,
                "status_code": None,
                "request_id": "",
                "message": "skipped: no question_id from search seed",
                "response": None,
            }
        )

    if answer_id:
        comment = call_get("/api/v1/zhihu/web/fetch_comment_v5", {"answer_id": answer_id, "offset": 0, "limit": 10})
        # Try sub comment using first comment id if available.
        sub_comment_id = ""
        p = _payload(comment.get("response", {}).get("data"))
        if isinstance(p, dict):
            data = p.get("data")
            if isinstance(data, list) and data:
                first = data[0] if isinstance(data[0], dict) else {}
                sub_comment_id = str(first.get("id") or "")
        if sub_comment_id:
            call_get("/api/v1/zhihu/web/fetch_sub_comment_v5", {"comment_id": sub_comment_id, "offset": 0, "limit": 10})
        else:
            blocked.append(
                {
                    "method": "GET",
                    "endpoint": "/api/v1/zhihu/web/fetch_sub_comment_v5",
                    "params": {"comment_id": ""},
                    "ok": False,
                    "status_code": None,
                    "request_id": "",
                    "message": "skipped: no comment_id from fetch_comment_v5 seed",
                    "response": None,
                }
            )
    else:
        blocked.append(
            {
                "method": "GET",
                "endpoint": "/api/v1/zhihu/web/fetch_comment_v5",
                "params": {"answer_id": ""},
                "ok": False,
                "status_code": None,
                "request_id": "",
                "message": "skipped: no answer_id from search seed",
                "response": None,
            }
        )
        blocked.append(
            {
                "method": "GET",
                "endpoint": "/api/v1/zhihu/web/fetch_sub_comment_v5",
                "params": {"comment_id": ""},
                "ok": False,
                "status_code": None,
                "request_id": "",
                "message": "skipped: no answer_id/comment_id from seed",
                "response": None,
            }
        )

    if article_id:
        call_get("/api/v1/zhihu/web/fetch_column_article_detail", {"article_id": article_id})
        call_get("/api/v1/zhihu/web/fetch_column_comment_config", {"article_id": article_id})
        call_get("/api/v1/zhihu/web/fetch_column_recommend", {"article_id": article_id, "offset": 0, "limit": 10})
        call_get("/api/v1/zhihu/web/fetch_column_relationship", {"article_id": article_id})
    else:
        for ep in [
            "/api/v1/zhihu/web/fetch_column_article_detail",
            "/api/v1/zhihu/web/fetch_column_comment_config",
            "/api/v1/zhihu/web/fetch_column_recommend",
            "/api/v1/zhihu/web/fetch_column_relationship",
        ]:
            blocked.append(
                {
                    "method": "GET",
                    "endpoint": ep,
                    "params": {"article_id": ""},
                    "ok": False,
                    "status_code": None,
                    "request_id": "",
                    "message": "skipped: no article_id from search seed",
                    "response": None,
                }
            )

    # 5) AI endpoints.
    ai = call_get("/api/v1/zhihu/web/fetch_ai_search", {"message_content": args.keyword})
    ai_message_ids: List[str] = []
    ai_payload = _payload(ai.get("response", {}).get("data"))
    if isinstance(ai_payload, dict):
        recv = ai_payload.get("recv_message") if isinstance(ai_payload.get("recv_message"), dict) else {}
        send = ai_payload.get("send_message") if isinstance(ai_payload.get("send_message"), dict) else {}
        for mid in [recv.get("message_id"), send.get("message_id"), ai_payload.get("message_id"), ai_payload.get("id")]:
            m = str(mid or "").strip()
            if m and m not in ai_message_ids:
                ai_message_ids.append(m)
    if ai_message_ids:
        for mid in ai_message_ids:
            call_get("/api/v1/zhihu/web/fetch_ai_search_result", {"message_id": mid})
    else:
        blocked.append(
            {
                "method": "GET",
                "endpoint": "/api/v1/zhihu/web/fetch_ai_search_result",
                "params": {"message_id": ""},
                "ok": False,
                "status_code": None,
                "request_id": "",
                "message": "skipped: no message_id from fetch_ai_search seed",
                "response": None,
            }
        )

    # 6) User profile chain (seed from user_search if possible).
    user_token = ""
    for r in results:
        if r["endpoint"] == "/api/v1/zhihu/web/fetch_user_search_v3" and isinstance(r.get("response"), dict):
            p = _payload(r["response"].get("data"))
            if isinstance(p, dict):
                data = p.get("data")
                if isinstance(data, list) and data:
                    obj = data[0].get("object") if isinstance(data[0], dict) else {}
                    if isinstance(obj, dict):
                        user_token = str(obj.get("url_token") or obj.get("id") or "")
            break
    if user_token:
        call_get("/api/v1/zhihu/web/fetch_user_info", {"user_url_token": user_token})
        call_get("/api/v1/zhihu/web/fetch_user_followees", {"user_url_token": user_token, "offset": 0, "limit": 10})
        call_get("/api/v1/zhihu/web/fetch_user_followers", {"user_url_token": user_token, "offset": 0, "limit": 10})
        call_get("/api/v1/zhihu/web/fetch_user_follow_topics", {"user_url_token": user_token, "offset": 0, "limit": 10})
        call_get("/api/v1/zhihu/web/fetch_user_follow_questions", {"user_url_token": user_token, "offset": 0, "limit": 10})
        call_get("/api/v1/zhihu/web/fetch_user_follow_columns", {"user_url_token": user_token, "offset": 0, "limit": 10})
        call_get("/api/v1/zhihu/web/fetch_user_follow_collections", {"user_url_token": user_token, "offset": 0, "limit": 10})

    raw = {
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "keyword": args.keyword,
        "seed": {"answer_id": answer_id, "question_id": question_id, "article_id": article_id, "user_url_token": user_token},
        "results": results,
        "blocked": blocked,
    }
    raw_path = raw_dir / f"{args.project}_zhihu_api_validation_raw_{run_id}.json"
    raw_path.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")

    failed = [r for r in results if (r.get("status_code") is not None and int(r["status_code"]) >= 400)]
    success = [r for r in results if r.get("status_code") is not None and int(r["status_code"]) < 400 and r.get("ok")]

    md_path = review_dir / f"{args.project}_zhihu_api_validation_report_{run_id}.md"
    lines = [
        "# Zhihu API 全链路验证报告",
        "",
        f"- run_id: `{run_id}`",
        f"- keyword: `{args.keyword}`",
        f"- total_cases: {len(results)}",
        f"- success_cases: {len(success)}",
        f"- failed_cases: {len(failed)}",
        f"- blocked_cases: {len(blocked)}",
        f"- raw_json: `{raw_path}`",
        "",
        "## 报错接口（给 TikHub 技术）",
        "",
        "| method | endpoint | status | request_id | message |",
        "|---|---|---:|---|---|",
    ]
    for r in failed:
        lines.append(
            f"| {r.get('method','')} | {r.get('endpoint','')} | "
            f"{'' if r.get('status_code') is None else r.get('status_code')} | "
            f"`{r.get('request_id','')}` | {str(r.get('message','')).replace('|',' ')} |"
        )
    if blocked:
        lines.extend(
            [
                "",
                "## 未测接口（参数种子不足）",
                "",
                "| method | endpoint | reason |",
                "|---|---|---|",
            ]
        )
        for r in blocked:
            lines.append(
                f"| {r.get('method','')} | {r.get('endpoint','')} | {str(r.get('message','')).replace('|',' ')} |"
            )
    lines.extend(
        [
            "",
            "## 可用接口（已本地留档）",
            "",
            "| method | endpoint | status | request_id |",
            "|---|---|---:|---|",
        ]
    )
    for r in success:
        lines.append(
            f"| {r.get('method','')} | {r.get('endpoint','')} | {r.get('status_code')} | `{r.get('request_id','')}` |"
        )

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"run_id={run_id} total={len(results)} success={len(success)} failed={len(failed)}")
    print(f"raw={raw_path}")
    print(f"report={md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
