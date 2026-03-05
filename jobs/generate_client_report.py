#!/usr/bin/env python3
import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Dict, Tuple

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.deepseek_client import load_deepseek_config
from collector.path_manager import build_artifact_path, now_run_id
from collector.run_index import append_run_record


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Generate a client-facing report from sentiment report + requirement notes via DeepSeek."
    )
    p.add_argument("--project", required=True, help="Project name, e.g. evomap")
    p.add_argument("--platform", default="xiaohongshu", help="Platform name")
    p.add_argument("--eval-report", required=True, help="Input sentiment evaluation report markdown path")
    p.add_argument("--requirement-doc", required=True, help="Input requirement definition markdown path")
    p.add_argument("--run-id", default="", help="Optional run id, default now")
    p.add_argument("--max-chars", type=int, default=24000, help="Max chars to send per source doc")
    p.add_argument("--temperature", type=float, default=0.2, help="DeepSeek temperature")
    p.add_argument("--request-timeout", type=int, default=60, help="Request timeout seconds")
    p.add_argument("--retries", type=int, default=2, help="Retry count on request failure")
    return p.parse_args()


def read_text_fallback(path: Path) -> str:
    encodings = ("utf-8", "utf-8-sig", "gb18030", "gbk")
    for enc in encodings:
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="ignore")


def extract_metrics(report_text: str) -> Dict[str, str]:
    keys = [
        "content_total",
        "comment_total",
        "negative_content_count",
        "negative_comment_count",
    ]
    out: Dict[str, str] = {}
    for k in keys:
        m = re.search(rf"-\s*{re.escape(k)}:\s*([0-9]+)", report_text)
        out[k] = m.group(1) if m else "N/A"
    return out


def call_deepseek_markdown(
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    request_timeout: int,
    retries: int,
) -> Tuple[str, str]:
    cfg = load_deepseek_config()
    url = f"{cfg.base_url.rstrip('/')}/v1/chat/completions"
    body = {
        "model": cfg.model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
    }
    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {cfg.api_key}",
    }
    last_err = None
    timeout = max(10, int(request_timeout or cfg.timeout))
    for i in range(max(0, retries) + 1):
        try:
            resp = requests.post(url, json=body, headers=headers, timeout=timeout)
            if resp.status_code != 200:
                raise RuntimeError(f"DeepSeek HTTP {resp.status_code}: {resp.text[:500]}")
            data = resp.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            if not content:
                raise RuntimeError("DeepSeek returned empty content")
            return cfg.model, content
        except Exception as e:
            last_err = e
            if i >= max(0, retries):
                break
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"DeepSeek request failed after retries: {type(last_err).__name__}: {last_err}")


def main() -> int:
    args = parse_args()
    run_id = args.run_id.strip() or now_run_id()

    eval_path = Path(args.eval_report)
    req_path = Path(args.requirement_doc)
    if not eval_path.exists():
        raise SystemExit(f"missing eval report: {eval_path}")
    if not req_path.exists():
        raise SystemExit(f"missing requirement doc: {req_path}")

    eval_text = read_text_fallback(eval_path)
    req_text = read_text_fallback(req_path)
    metrics = extract_metrics(eval_text)

    eval_text = eval_text[: max(1000, args.max_chars)]
    req_text = req_text[: max(1000, args.max_chars)]

    system_prompt = (
        "你是资深舆情顾问与客户沟通专家。"
        "你将把“会议语音转写风格/存在口语与错码噪声”的材料，整理成可直接给客户的正式报告。"
        "要求：\n"
        "1) 语言专业、清晰、可执行；\n"
        "2) 不夸大、不虚构，必须基于输入事实；\n"
        "3) 对错码/口语表达做润色归一，但不改变事实；\n"
        "4) 输出为 Markdown，仅输出正文，不要解释过程。"
    )

    user_prompt = f"""
请基于以下两份材料，生成一份“客户版舆情分析报告”。

固定事实（必须保留，不可改动）：
- content_total: {metrics["content_total"]}
- comment_total: {metrics["comment_total"]}
- negative_content_count: {metrics["negative_content_count"]}
- negative_comment_count: {metrics["negative_comment_count"]}

报告结构要求（按此顺序）：
1. 报告概览（1-2段）
2. 核心发现（3-6条，客户可读）
3. 风险判断（分级：高/中/低，并给依据）
4. 处置建议（按“24小时内 / 3天内 / 2周内”）
5. 对外沟通建议（公关口径与禁区）
6. 附录：监测口径与数据说明（简版）

写作风格：
- 面向业务与管理层，不写代码细节。
- 将语音纪要的口语表述转换为正式书面语。
- 对明显乱码文本做“语义归纳”而非逐字复述。

材料A（评估报告）：
```markdown
{eval_text}
```

材料B（需求定义/会议语音整理）：
```markdown
{req_text}
```
""".strip()

    model, report_md = call_deepseek_markdown(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=args.temperature,
        request_timeout=args.request_timeout,
        retries=args.retries,
    )

    out_path = build_artifact_path(
        project=args.project,
        platform=args.platform,
        entity="client_report",
        stage="review",
        run_id=run_id,
        ext="md",
    )
    out_path.write_text(report_md.strip() + "\n", encoding="utf-8")

    append_run_record(
        project=args.project,
        record={
            "run_id": run_id,
            "task": "generate_client_report",
            "status": "success",
            "platform": args.platform,
            "model_version": model,
            "input_eval_report": str(eval_path),
            "input_requirement_doc": str(req_path),
            "artifacts": {
                "client_report_md": str(out_path),
            },
        },
    )

    print(f"run_id={run_id} model={model} output={out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
