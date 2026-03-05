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
from collector.path_manager import resolve_legacy_output_base
from collector.tikhub_client import TikHubClient


TOP_ENDPOINT = "/api/v1/xiaohongshu/app_v2/get_note_comments"
DETAIL_ENDPOINT = "/api/v1/xiaohongshu/app_v2/get_note_sub_comments"
DETAIL_FALLBACK_ENDPOINT = "/api/v1/xiaohongshu/web_v2/fetch_sub_comments"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Validate XHS comment completeness: list comments first, then fetch detail by comment_id"
    )
    p.add_argument("--note-id", required=True, help="Xiaohongshu note_id")
    p.add_argument("--project", default="evomap", help="Project name")
    p.add_argument(
        "--output-dir",
        default="data/validation/results",
        help="Directory for validation outputs",
    )
    return p.parse_args()


def _now_ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _parse_cursor(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw:
        try:
            return json.loads(raw)
        except Exception:
            return {}
    return {}


def _inner_top(resp: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(resp.get("data"), dict):
        return {}
    return (((resp.get("data") or {}).get("data") or {}).get("data") or {})


def _inner_detail(resp: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(resp.get("data"), dict):
        return {}
    return (((resp.get("data") or {}).get("data") or {}).get("data") or {})


def _request_id_from_response(resp: Dict[str, Any]) -> str:
    data = resp.get("data")
    if isinstance(data, dict):
        if isinstance(data.get("request_id"), str):
            return data["request_id"]
        detail = data.get("detail")
        if isinstance(detail, dict) and isinstance(detail.get("request_id"), str):
            return detail["request_id"]
    return ""


def _build_markdown(summary: Dict[str, Any], rows: List[Dict[str, Any]]) -> str:
    lines: List[str] = []
    lines.append("# 小红书评论完整性验证报告")
    lines.append("")
    lines.append(f"- note_id: `{summary['note_id']}`")
    lines.append(f"- generated_at: `{summary['generated_at']}`")
    lines.append(f"- list_requests/pages: `{summary['list_requests']}/{summary['list_pages']}`")
    lines.append(f"- detail_requests: `{summary['detail_requests']}`")
    lines.append("")
    lines.append("## 汇总")
    lines.append("")
    lines.append("| 指标 | 值 |")
    lines.append("|---|---:|")
    lines.append(f"| 一级评论总数 | {summary['top_comments']} |")
    lines.append(f"| 有二级评论的一级评论数 | {summary['top_with_sub']} |")
    lines.append(f"| 二级评论应有总数（列表声明） | {summary['expected_sub_sum']} |")
    lines.append(f"| 二级评论实得总数（详情抓取） | {summary['fetched_sub_sum']} |")
    lines.append(f"| 一级评论匹配数（实得 >= 应有） | {summary['matched_top']}/{summary['top_comments']} |")
    lines.append(f"| 不匹配数（实得 < 应有） | {summary['under_count']} |")
    lines.append("")
    lines.append("## 明细（按是否匹配排序）")
    lines.append("")
    lines.append("| comment_id | expected_sub | fetched_sub | matched | detail_ok | pages | fallback | like_count | content_preview |")
    lines.append("|---|---:|---:|---|---|---:|---|---:|---|")
    for r in rows:
        preview = str(r["content_preview"]).replace("|", "/")
        lines.append(
            "| `{comment_id}` | {expected_sub} | {fetched_sub} | {matched} | {detail_ok} | {detail_pages} | {used_fallback} | {like_count} | {preview} |".format(
                comment_id=r["comment_id"],
                expected_sub=r["expected_sub"],
                fetched_sub=r["fetched_sub"],
                matched=r["matched"],
                detail_ok=r["detail_ok"],
                detail_pages=r["detail_pages"],
                used_fallback=r["used_fallback"],
                like_count=r["like_count"],
                preview=preview,
            )
        )

    lines.append("")
    lines.append("## 结论")
    lines.append("")
    if summary["under_count"] == 0:
        lines.append("- 本次验证未发现“列表声明数量 > 详情实际抓取数量”的缺口。")
        lines.append("- 该帖子在“先列表后详情”的链路下，二级评论数据完整。")
    else:
        lines.append("- 存在不匹配评论，请优先复查明细中 `matched=False` 的行。")
    return "\n".join(lines) + "\n"


def main() -> int:
    args = parse_args()
    note_id = args.note_id.strip()
    if not note_id:
        raise ValueError("note_id is empty")

    out_dir = resolve_legacy_output_base(Path(args.output_dir), project=args.project)
    out_dir.mkdir(parents=True, exist_ok=True)

    ts = _now_ts()
    raw_jsonl_path = out_dir / f"xhs_comment_validation_{note_id}_{ts}_raw.jsonl"
    summary_json_path = out_dir / f"xhs_comment_validation_{note_id}_{ts}_summary.json"
    report_md_path = out_dir / f"xhs_comment_validation_{note_id}_{ts}_report.md"

    client = TikHubClient(load_config())
    raw_records: List[Dict[str, Any]] = []

    # A) list comments first
    list_pages = 0
    list_requests = 0
    comments: Dict[str, Dict[str, Any]] = {}
    params: Dict[str, Any] = {"note_id": note_id}
    sort_strategy = ""
    while True:
        list_pages += 1
        resp = client.get(TOP_ENDPOINT, params=params)
        list_requests += 1
        raw_records.append(
            {
                "phase": "list",
                "note_id": note_id,
                "endpoint": TOP_ENDPOINT,
                "params": params,
                "status_code": resp.get("status_code"),
                "ok": resp.get("ok"),
                "request_id": _request_id_from_response(resp),
                "response": resp.get("data"),
                "collected_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        if not resp.get("ok"):
            break

        data = _inner_top(resp)
        if data.get("current_sort_strategy"):
            sort_strategy = str(data.get("current_sort_strategy"))
        for c in data.get("comments") or []:
            cid = str(c.get("id") or "").strip()
            if not cid:
                continue
            if cid not in comments:
                comments[cid] = {
                    "sub_comment_count": int(c.get("sub_comment_count") or 0),
                    "like_count": int(c.get("like_count") or 0),
                    "content_preview": str(c.get("content") or "").replace("\n", " ").strip()[:80],
                }

        if not data.get("has_more"):
            break
        cursor = _parse_cursor(data.get("cursor"))
        if not cursor:
            break
        params = {"note_id": note_id}
        if cursor.get("cursor") is not None:
            params["cursor"] = cursor["cursor"]
        if cursor.get("index") is not None:
            params["index"] = cursor["index"]
        if sort_strategy:
            params["sort_strategy"] = sort_strategy
        if list_pages >= 30:
            break

    # B) fetch detail by each comment_id from list result
    detail_requests = 0
    rows: List[Dict[str, Any]] = []
    for cid, meta in comments.items():
        expected = int(meta["sub_comment_count"])
        got_ids = set()
        used_fallback = False
        detail_ok = True
        detail_pages = 0

        if expected > 0:
            dparams: Dict[str, Any] = {"note_id": note_id, "comment_id": cid}
            while True:
                detail_pages += 1
                resp = client.get(DETAIL_ENDPOINT, params=dparams)
                detail_requests += 1
                used_ep = DETAIL_ENDPOINT

                if (not resp.get("ok")) and resp.get("status_code") == 404:
                    resp = client.get(DETAIL_FALLBACK_ENDPOINT, params=dparams)
                    detail_requests += 1
                    used_fallback = True
                    used_ep = DETAIL_FALLBACK_ENDPOINT

                raw_records.append(
                    {
                        "phase": "detail",
                        "note_id": note_id,
                        "comment_id": cid,
                        "endpoint": used_ep,
                        "params": dparams,
                        "status_code": resp.get("status_code"),
                        "ok": resp.get("ok"),
                        "request_id": _request_id_from_response(resp),
                        "response": resp.get("data"),
                        "collected_at": datetime.now(timezone.utc).isoformat(),
                    }
                )

                if not resp.get("ok"):
                    detail_ok = False
                    break
                data = _inner_detail(resp)
                for c in data.get("comments") or []:
                    sid = str(c.get("id") or "").strip()
                    if sid:
                        got_ids.add(sid)
                if not data.get("has_more"):
                    break
                cursor = _parse_cursor(data.get("cursor"))
                if not cursor:
                    break
                dparams = {"note_id": note_id, "comment_id": cid}
                if cursor.get("cursor") is not None:
                    dparams["cursor"] = cursor["cursor"]
                if cursor.get("index") is not None:
                    dparams["index"] = cursor["index"]
                if detail_pages >= 30:
                    detail_ok = False
                    break

        got = len(got_ids)
        rows.append(
            {
                "comment_id": cid,
                "expected_sub": expected,
                "fetched_sub": got,
                "matched": got >= expected,
                "detail_ok": detail_ok,
                "detail_pages": detail_pages,
                "used_fallback": used_fallback,
                "like_count": int(meta["like_count"]),
                "content_preview": str(meta["content_preview"]),
            }
        )

    rows.sort(key=lambda x: (x["matched"], -x["expected_sub"], -x["fetched_sub"]))
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "note_id": note_id,
        "top_comments": len(rows),
        "top_with_sub": sum(1 for r in rows if r["expected_sub"] > 0),
        "expected_sub_sum": sum(r["expected_sub"] for r in rows),
        "fetched_sub_sum": sum(r["fetched_sub"] for r in rows),
        "matched_top": sum(1 for r in rows if r["matched"]),
        "under_count": sum(1 for r in rows if r["fetched_sub"] < r["expected_sub"]),
        "list_requests": list_requests,
        "list_pages": list_pages,
        "detail_requests": detail_requests,
    }

    with raw_jsonl_path.open("w", encoding="utf-8") as f:
        for rec in raw_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    summary_json_path.write_text(
        json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    report_md_path.write_text(_build_markdown(summary, rows), encoding="utf-8")

    print(
        "note_id={} raw_jsonl={} report_md={} summary_json={}".format(
            note_id, raw_jsonl_path, report_md_path, summary_json_path
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
