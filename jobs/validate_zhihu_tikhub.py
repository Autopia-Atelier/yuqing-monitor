#!/usr/bin/env python3
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.config import load_config
from collector.path_manager import resolve_legacy_output_base
from collector.tikhub_client import TikHubClient


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Validate Zhihu Web endpoints on TikHub")
    p.add_argument("--keyword", default="evomap", help="Search keyword")
    p.add_argument("--project", default="evomap", help="Project name")
    p.add_argument("--output-dir", default="data/validation/results", help="Output directory")
    return p.parse_args()


def _now_ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _cases(keyword: str) -> List[Dict[str, Any]]:
    return [
        {
            "endpoint": "/api/v1/zhihu/web/fetch_article_search_v3",
            "params": {"keyword": keyword, "offset": 0, "limit": 20},
            "expect": "article search results",
        },
        {
            "endpoint": "/api/v1/zhihu/web/fetch_topic_search_v3",
            "params": {"keyword": keyword, "offset": 0, "limit": 20},
            "expect": "topic search results (possible question refs)",
        },
        {
            "endpoint": "/api/v1/zhihu/web/fetch_video_search_v3",
            "params": {"keyword": keyword, "offset": 0, "limit": 20},
            "expect": "video search results",
        },
        {
            "endpoint": "/api/v1/zhihu/web/fetch_hot_list",
            "params": {"limit": "20"},
            "expect": "hot list",
        },
    ]


def _build_markdown(report: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# Zhihu TikHub 接口验证报告")
    lines.append("")
    lines.append(f"- generated_at: `{report['generated_at']}`")
    lines.append(f"- keyword: `{report['keyword']}`")
    lines.append("")
    lines.append("| endpoint | ok | status | params | note |")
    lines.append("|---|---|---:|---|---|")
    for row in report["results"]:
        lines.append(
            "| {endpoint} | {ok} | {status} | `{params}` | {note} |".format(
                endpoint=row["endpoint"],
                ok=row["ok"],
                status=row["status_code"] if row["status_code"] is not None else "",
                params=json.dumps(row["params"], ensure_ascii=False),
                note=row["note"],
            )
        )
    lines.append("")
    lines.append("## 结论")
    lines.append("")
    lines.append(report["conclusion"])
    return "\n".join(lines) + "\n"


def main() -> int:
    args = parse_args()
    out_dir = resolve_legacy_output_base(Path(args.output_dir), project=args.project)
    out_dir.mkdir(parents=True, exist_ok=True)

    client = TikHubClient(load_config())
    results: List[Dict[str, Any]] = []
    all_400 = True

    for c in _cases(args.keyword):
        r = client.get(c["endpoint"], params=c["params"])
        status = r.get("status_code")
        if status != 400:
            all_400 = False
        note = ""
        data = r.get("data")
        if isinstance(data, dict) and isinstance(data.get("detail"), dict):
            note = str(data["detail"].get("message_zh") or data["detail"].get("message") or "")
        results.append(
            {
                "endpoint": c["endpoint"],
                "params": c["params"],
                "ok": bool(r.get("ok")),
                "status_code": status,
                "expect": c["expect"],
                "note": note,
            }
        )

    conclusion = (
        "当前测试环境下，Zhihu Web 端点统一返回 HTTP 400，无法从 `fetch_article_search_v3` 获取搜索结果，"
        "因此不能提取 question_id。建议后续用可用的 demo 参数或联系 TikHub 支持排查。"
        if all_400
        else "部分端点可用，建议基于可用端点继续抽取 question_id 并扩展回归。"
    )

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "keyword": args.keyword,
        "results": results,
        "conclusion": conclusion,
    }
    ts = _now_ts()
    json_path = out_dir / f"zhihu_tikhub_validation_{ts}.json"
    md_path = out_dir / f"zhihu_tikhub_validation_{ts}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(_build_markdown(report), encoding="utf-8")
    print(f"cases={len(results)} json={json_path} md={md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
