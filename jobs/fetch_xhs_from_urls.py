#!/usr/bin/env python3
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import random

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.config import load_config
from collector.tikhub_client import TikHubClient


NOTE_ENDPOINT = "/api/v1/xiaohongshu/app/get_note_info"
TOP_COMMENT_ENDPOINT = "/api/v1/xiaohongshu/web_v2/fetch_note_comments"
SUB_COMMENT_ENDPOINT = "/api/v1/xiaohongshu/web_v2/fetch_sub_comments"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Fetch XHS note raw data from URL list")
    p.add_argument("--input-file", required=True, help="Text file containing one URL per line")
    p.add_argument("--output-root", required=True, help="Output root directory")
    p.add_argument("--limit", type=int, default=3, help="How many URLs to process (0 = all)")
    p.add_argument("--max-top-pages", type=int, default=30, help="Max pages for top comments")
    p.add_argument("--max-sub-pages", type=int, default=30, help="Max pages for sub comments of each top comment")
    p.add_argument("--workers", type=int, default=3, help="Parallel workers")
    p.add_argument("--sub-workers", type=int, default=4, help="Parallel workers for sub-comment threads within one note")
    p.add_argument("--sub-mode", choices=["full", "lite", "off"], default="full", help="Sub-comment fetch strategy")
    p.add_argument("--lite-max-threads", type=int, default=6, help="When sub-mode=lite, only fetch this many hottest sub threads")
    p.add_argument("--sub-complete-threshold", type=float, default=0.95, help="Treat sub-thread as complete when loaded/expected reaches threshold")
    p.add_argument("--sub-retry-max", type=int, default=3, help="Max retries per sub-comment page request")
    p.add_argument("--sub-retry-base-sleep", type=float, default=1.0, help="Base sleep seconds for sub-comment retry backoff")
    p.add_argument("--sub-no-new-stop-pages", type=int, default=2, help="Stop sub-thread if this many pages in a row return no new comments")
    p.add_argument("--note-time-budget", type=int, default=180, help="Max seconds per note")
    p.add_argument("--skip-existing", action="store_true", help="Skip note_id folder if already has all_info file")
    p.add_argument("--checkpoint-file", default="", help="Optional jsonl checkpoint file for resuming")
    return p.parse_args()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_note_id(url: str) -> str:
    path = urlparse(url).path.strip("/")
    parts = path.split("/")
    if len(parts) >= 2 and parts[0] == "explore":
        return parts[1]
    return ""


def parse_cursor(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            return {"cursor": raw}
    return {}


def inner_data(payload: Any) -> Dict[str, Any]:
    cur = payload
    for _ in range(5):
        if not isinstance(cur, dict):
            return {}
        if "data" in cur and isinstance(cur["data"], dict):
            cur = cur["data"]
            continue
        return cur
    return cur if isinstance(cur, dict) else {}


def extract_note_obj(resp_data: Any) -> Dict[str, Any]:
    if not isinstance(resp_data, dict):
        return {}
    outer = resp_data.get("data")
    if isinstance(outer, dict):
        data_list = outer.get("data")
        if isinstance(data_list, list) and data_list:
            bucket = data_list[0]
            if isinstance(bucket, dict):
                note_list = bucket.get("note_list")
                if isinstance(note_list, list) and note_list and isinstance(note_list[0], dict):
                    return note_list[0]
    return {}


def read_urls(input_file: Path, limit: int) -> List[str]:
    urls: List[str] = []
    for line in input_file.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or not s.startswith("http"):
            continue
        urls.append(s)
    if limit > 0:
        return urls[:limit]
    return urls


def fetch_page_html(url: str) -> str:
    try:
        resp = requests.get(
            url,
            timeout=20,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
            },
        )
        return resp.text
    except Exception:
        return ""


def load_checkpoint_ids(path: Path) -> set:
    done: set = set()
    if not path.exists():
        return done
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
        except Exception:
            continue
        nid = str(obj.get("note_id") or "").strip()
        ok = bool(obj.get("ok"))
        if nid and ok:
            done.add(nid)
    return done


def append_checkpoint(path: Path, row: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def calc_sub_target(expected: int, threshold: float) -> int:
    if expected <= 0:
        return 0
    safe = max(0.0, min(1.0, threshold))
    target = int(expected * safe + 0.999999)
    return max(1, min(expected, target))


def fetch_sub_comment_thread(
    cfg: Any,
    note_id: str,
    comment: Dict[str, Any],
    max_sub_pages: int,
    deadline_ts: float,
    sub_complete_threshold: float,
    sub_retry_max: int,
    sub_retry_base_sleep: float,
    sub_no_new_stop_pages: int,
) -> Dict[str, Any]:
    cid = str(comment.get("id") or "").strip()
    expected = int(comment.get("sub_comment_count") or 0)
    if not cid or expected <= 0:
        return {
            "comment_id": cid,
            "expected": expected,
            "target": 0,
            "loaded": 0,
            "complete": expected <= 0,
            "sub_items": [],
            "pages": [],
            "failures": [],
        }

    client = TikHubClient(cfg)
    got_ids: set = set()
    got_items: List[Dict[str, Any]] = []
    pages: List[Dict[str, Any]] = []
    failures: List[Dict[str, Any]] = []
    dparams: Dict[str, Any] = {"note_id": note_id, "comment_id": cid}
    target = calc_sub_target(expected, sub_complete_threshold)
    no_new_streak = 0

    for _ in range(max_sub_pages):
        if time.time() > deadline_ts:
            break

        dresp: Optional[Dict[str, Any]] = None
        page_success = False
        max_attempts = max(1, sub_retry_max + 1)
        for attempt in range(1, max_attempts + 1):
            if time.time() > deadline_ts:
                break
            dresp = client.get(SUB_COMMENT_ENDPOINT, params=dparams)
            if dresp.get("ok"):
                page_success = True
                if attempt > 1:
                    failures.append(
                        {
                            "comment_id": cid,
                            "params": dict(dparams),
                            "attempt": attempt,
                            "event": "retry_success",
                        }
                    )
                break
            failures.append(
                {
                    "comment_id": cid,
                    "params": dict(dparams),
                    "attempt": attempt,
                    "event": "request_fail",
                    "status_code": dresp.get("status_code"),
                }
            )
            if attempt < max_attempts:
                backoff = max(0.1, sub_retry_base_sleep) * (2 ** (attempt - 1))
                jitter = random.uniform(0.0, 0.3)
                sleep_s = min(8.0, backoff + jitter)
                if time.time() + sleep_s <= deadline_ts:
                    time.sleep(sleep_s)

        if not dresp:
            break

        pages.append(
            {
                "endpoint": SUB_COMMENT_ENDPOINT,
                "params": dict(dparams),
                "ok": dresp.get("ok"),
                "status_code": dresp.get("status_code"),
                "data": dresp.get("data"),
            }
        )

        if not page_success:
            break

        ddata = inner_data(dresp.get("data"))
        page_sub = ddata.get("comments") or []
        if not isinstance(page_sub, list):
            page_sub = []
        page_new = 0
        for sc in page_sub:
            if not isinstance(sc, dict):
                continue
            sid = str(sc.get("id") or "").strip()
            if sid and sid not in got_ids:
                got_ids.add(sid)
                got_items.append(sc)
                page_new += 1

        if page_new <= 0:
            no_new_streak += 1
        else:
            no_new_streak = 0

        if target > 0 and len(got_items) >= target:
            break
        if sub_no_new_stop_pages > 0 and no_new_streak >= sub_no_new_stop_pages:
            failures.append(
                {
                    "comment_id": cid,
                    "params": dict(dparams),
                    "event": "stop_no_new_pages",
                    "no_new_streak": no_new_streak,
                }
            )
            break

        if not ddata.get("has_more"):
            break
        dcursor = parse_cursor(ddata.get("cursor"))
        if not dcursor:
            break
        next_dparams: Dict[str, Any] = {"note_id": note_id, "comment_id": cid}
        if dcursor.get("cursor") is not None:
            next_dparams["cursor"] = dcursor.get("cursor")
        if dcursor.get("index") is not None:
            next_dparams["index"] = dcursor.get("index")
        dparams = next_dparams

    loaded = len(got_items)
    return {
        "comment_id": cid,
        "expected": expected,
        "target": target,
        "loaded": loaded,
        "complete": loaded >= target,
        "sub_items": got_items,
        "pages": pages,
        "failures": failures,
    }


def fetch_note_bundle(
    cfg: Any,
    client: TikHubClient,
    note_id: str,
    source_url: str,
    max_top_pages: int,
    max_sub_pages: int,
    sub_workers: int,
    sub_mode: str,
    lite_max_threads: int,
    note_time_budget: int,
    sub_complete_threshold: float,
    sub_retry_max: int,
    sub_retry_base_sleep: float,
    sub_no_new_stop_pages: int,
) -> Dict[str, Any]:
    started = time.time()
    deadline_ts = started + max(1, note_time_budget)
    detail_resp = client.get(NOTE_ENDPOINT, params={"note_id": note_id})
    note_obj = extract_note_obj(detail_resp.get("data"))

    top_pages: List[Dict[str, Any]] = []
    sub_pages: Dict[str, List[Dict[str, Any]]] = {}
    top_comments: List[Dict[str, Any]] = []
    top_seen: set = set()
    sort_strategy = ""

    params: Dict[str, Any] = {"note_id": note_id}
    for _ in range(max_top_pages):
        if time.time() > deadline_ts:
            break
        resp = client.get(TOP_COMMENT_ENDPOINT, params=params)
        top_pages.append(
            {
                "endpoint": TOP_COMMENT_ENDPOINT,
                "params": dict(params),
                "ok": resp.get("ok"),
                "status_code": resp.get("status_code"),
                "data": resp.get("data"),
            }
        )
        if not resp.get("ok"):
            break
        data = inner_data(resp.get("data"))
        if data.get("current_sort_strategy"):
            sort_strategy = str(data.get("current_sort_strategy"))
        page_comments = data.get("comments") or []
        if not isinstance(page_comments, list):
            page_comments = []
        for c in page_comments:
            if not isinstance(c, dict):
                continue
            cid = str(c.get("id") or "").strip()
            if not cid or cid in top_seen:
                continue
            top_seen.add(cid)
            c["sub_comments"] = []
            top_comments.append(c)

        if not data.get("has_more"):
            break
        cursor = parse_cursor(data.get("cursor"))
        if not cursor:
            break
        next_params: Dict[str, Any] = {"note_id": note_id}
        if sort_strategy:
            next_params["sort_strategy"] = sort_strategy
        if cursor.get("cursor") is not None:
            next_params["cursor"] = cursor.get("cursor")
        if cursor.get("index") is not None:
            next_params["index"] = cursor.get("index")
        params = next_params

    top_fetch_ms = int((time.time() - started) * 1000)
    sub_started = time.time()
    sub_expected_sum = 0
    sub_target_sum = 0
    sub_loaded_sum = 0
    sub_complete_count = 0
    sub_total_threads = 0
    sub_failed_threads = 0
    failed_sub_threads: List[Dict[str, Any]] = []

    for comment in top_comments:
        expected = int(comment.get("sub_comment_count") or 0)
        sub_expected_sum += max(expected, 0)
        sub_target_sum += calc_sub_target(max(expected, 0), sub_complete_threshold)
        if expected <= 0:
            comment["sub_comments_loaded"] = 0
            comment["sub_comments_expected"] = 0
            comment["sub_comments_target"] = 0
            comment["sub_comments_complete"] = True
            comment["sub_comments"] = []

    candidates = [c for c in top_comments if int(c.get("sub_comment_count") or 0) > 0]
    candidates.sort(key=lambda x: int(x.get("sub_comment_count") or 0), reverse=True)
    if sub_mode == "off":
        candidates = []
    elif sub_mode == "lite":
        candidates = candidates[: max(0, lite_max_threads)]

    sub_total_threads = len(candidates)
    if candidates and time.time() <= deadline_ts:
        with ThreadPoolExecutor(max_workers=max(1, sub_workers)) as sub_ex:
            fut_map = {
                sub_ex.submit(
                    fetch_sub_comment_thread,
                    cfg,
                    note_id,
                    c,
                    max_sub_pages,
                    deadline_ts,
                    sub_complete_threshold,
                    sub_retry_max,
                    sub_retry_base_sleep,
                    sub_no_new_stop_pages,
                ): c
                for c in candidates
            }
            done_threads = 0
            for fut in as_completed(fut_map):
                res = fut.result()
                cid = res["comment_id"]
                sub_pages[cid] = res["pages"]
                for c in top_comments:
                    if str(c.get("id") or "").strip() != cid:
                        continue
                    c["sub_comments"] = res["sub_items"]
                    c["sub_comments_loaded"] = res["loaded"]
                    c["sub_comments_expected"] = res["expected"]
                    c["sub_comments_target"] = res["target"]
                    c["sub_comments_complete"] = res["complete"]
                    if res.get("failures"):
                        c["sub_comments_failures"] = res["failures"]
                    break
                sub_loaded_sum += int(res["loaded"])
                if bool(res["complete"]):
                    sub_complete_count += 1
                else:
                    sub_failed_threads += 1
                    failed_sub_threads.append(
                        {
                            "comment_id": cid,
                            "expected": int(res["expected"]),
                            "target": int(res["target"]),
                            "loaded": int(res["loaded"]),
                            "failures": res.get("failures") or [],
                        }
                    )
                done_threads += 1
                print(
                    f"[SUB-PROGRESS] note_id={note_id} {done_threads}/{sub_total_threads} threads "
                    f"loaded={sub_loaded_sum}/{sub_expected_sum}",
                    flush=True,
                )

    for c in top_comments:
        if "sub_comments_loaded" not in c:
            exp = int(c.get("sub_comment_count") or 0)
            c["sub_comments_loaded"] = 0
            c["sub_comments_expected"] = exp
            c["sub_comments_target"] = calc_sub_target(exp, sub_complete_threshold)
            c["sub_comments_complete"] = exp <= 0
            c.setdefault("sub_comments", [])

    sub_fetch_ms = int((time.time() - sub_started) * 1000)
    total_ms = int((time.time() - started) * 1000)

    summary = {
        "comment_count": sum(int(c.get("sub_comment_count") or 0) for c in top_comments) + len(top_comments),
        "comment_count_l1": len(top_comments),
        "loaded_l1_count": len(top_comments),
        "sub_expected_sum": sub_expected_sum,
        "sub_target_sum": sub_target_sum,
        "sub_loaded_sum": sub_loaded_sum,
        "sub_complete_count": sub_complete_count,
        "sub_total_threads": sub_total_threads,
        "sub_failed_threads": sub_failed_threads,
        "sub_complete_threshold": sub_complete_threshold,
        "api_calls": len(top_pages) + sum(len(v) for v in sub_pages.values()) + 1,
        "perf": {
            "top_fetch_ms": top_fetch_ms,
            "sub_fetch_ms": sub_fetch_ms,
            "total_ms": total_ms,
            "deadline_hit": time.time() > deadline_ts,
            "sub_mode": sub_mode,
        },
    }

    return {
        "note_id": note_id,
        "source_url": source_url,
        "fetched_at": now_iso(),
        "note": {
            "title": note_obj.get("title"),
            "author": ((note_obj.get("user") or {}).get("nickname") if isinstance(note_obj.get("user"), dict) else None),
            "desc": note_obj.get("desc"),
            "raw": note_obj,
        },
        "comments": {"summary": summary, "list": top_comments},
        "raw_responses": {
            "note_detail": detail_resp,
            "top_comment_pages": top_pages,
            "sub_comment_pages": sub_pages,
            "sub_comment_failed_threads": failed_sub_threads,
        },
    }


def write_outputs(output_root: Path, bundle: Dict[str, Any], html: str) -> None:
    note_id = str(bundle["note_id"])
    out_dir = output_root / note_id
    out_dir.mkdir(parents=True, exist_ok=True)

    note_file = out_dir / f"xhs_note_{note_id}.json"
    snapshot_file = out_dir / f"xhs_note_{note_id}_fullsnapshot.json"
    full_file = out_dir / f"xhs_full_{note_id}.json"
    all_file = out_dir / f"xhs_all_info_{note_id}.json"
    page_file = out_dir / f"xhs_page_{note_id}.html"

    note_file.write_text(
        json.dumps(
            {
                "note_id": bundle["note_id"],
                "source_url": bundle["source_url"],
                "fetched_at": bundle["fetched_at"],
                "note": bundle["note"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    snapshot_file.write_text(json.dumps(bundle["raw_responses"]["note_detail"], ensure_ascii=False, indent=2), encoding="utf-8")
    full_file.write_text(json.dumps(bundle["raw_responses"], ensure_ascii=False, indent=2), encoding="utf-8")
    all_file.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    page_file.write_text(html, encoding="utf-8")


def main() -> int:
    args = parse_args()
    input_file = Path(args.input_file)
    output_root = Path(args.output_root)
    output_root.mkdir(parents=True, exist_ok=True)

    urls = read_urls(input_file, args.limit)
    if not urls:
        raise ValueError("No valid URLs found in input file")

    cfg = load_config()
    results: List[Tuple[str, str, bool, str]] = []
    checkpoint_path: Optional[Path] = Path(args.checkpoint_file) if args.checkpoint_file else None
    checkpoint_done: set = set()
    if checkpoint_path:
        checkpoint_done = load_checkpoint_ids(checkpoint_path)

    def _run_one(url: str) -> Tuple[str, str, bool, str]:
        note_id = parse_note_id(url)
        if not note_id:
            return (url, "", False, "cannot parse note_id")
        if checkpoint_path and note_id in checkpoint_done:
            print(f"[SKIP] note_id={note_id} checkpoint", flush=True)
            return (url, note_id, True, "skipped_checkpoint")
        if args.skip_existing:
            existing = output_root / note_id / f"xhs_all_info_{note_id}.json"
            if existing.exists():
                print(f"[SKIP] note_id={note_id} existing", flush=True)
                return (url, note_id, True, "skipped_existing")
        try:
            print(f"[START] note_id={note_id}", flush=True)
            client = TikHubClient(cfg)
            bundle = fetch_note_bundle(
                cfg=cfg,
                client=client,
                note_id=note_id,
                source_url=url,
                max_top_pages=args.max_top_pages,
                max_sub_pages=args.max_sub_pages,
                sub_workers=args.sub_workers,
                sub_mode=args.sub_mode,
                lite_max_threads=args.lite_max_threads,
                note_time_budget=args.note_time_budget,
                sub_complete_threshold=args.sub_complete_threshold,
                sub_retry_max=args.sub_retry_max,
                sub_retry_base_sleep=args.sub_retry_base_sleep,
                sub_no_new_stop_pages=args.sub_no_new_stop_pages,
            )
            html = fetch_page_html(url)
            write_outputs(output_root=output_root, bundle=bundle, html=html)
            print(f"[DONE] note_id={note_id}", flush=True)
            return (url, note_id, True, "ok")
        except Exception as e:
            print(f"[FAIL] note_id={note_id} error={e}", flush=True)
            return (url, note_id, False, str(e))

    workers = max(1, int(args.workers))
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = [ex.submit(_run_one, url) for url in urls]
        for fut in as_completed(futures):
            row = fut.result()
            results.append(row)
            if checkpoint_path:
                append_checkpoint(
                    checkpoint_path,
                    {
                        "time": now_iso(),
                        "url": row[0],
                        "note_id": row[1],
                        "ok": row[2],
                        "message": row[3],
                    },
                )

    print(json.dumps({"processed": len(results), "results": [
        {"url": u, "note_id": n, "ok": ok, "message": m} for (u, n, ok, m) in results
    ]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
