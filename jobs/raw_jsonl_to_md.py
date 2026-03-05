#!/usr/bin/env python3
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Convert raw JSONL records to Markdown (raw-preserving).")
    parser.add_argument("--input", required=True, help="Input JSONL path")
    parser.add_argument("--output", required=True, help="Output Markdown path")
    return parser.parse_args()


def load_records(path: Path) -> Tuple[List[Dict[str, Any]], List[Tuple[int, str]]]:
    records: List[Dict[str, Any]] = []
    bad_lines: List[Tuple[int, str]] = []

    with path.open("r", encoding="utf-8") as f:
        for idx, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    records.append(obj)
                else:
                    bad_lines.append((idx, "Line is valid JSON but not an object"))
            except json.JSONDecodeError as exc:
                bad_lines.append((idx, f"JSON decode error: {exc}"))

    return records, bad_lines


def md_escape(text: str) -> str:
    return text.replace("\n", " ").replace("\r", " ").strip()


def write_md(output_path: Path, src_path: Path, records: List[Dict[str, Any]], bad_lines: List[Tuple[int, str]]) -> None:
    generated_at = datetime.now(timezone.utc).isoformat()

    ok_count = 0
    fail_count = 0
    platform_counts: Dict[str, int] = {}

    for rec in records:
        platform = str(rec.get("platform", "unknown"))
        platform_counts[platform] = platform_counts.get(platform, 0) + 1
        resp = rec.get("response", {})
        if isinstance(resp, dict) and resp.get("ok") is True:
            ok_count += 1
        else:
            fail_count += 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as out:
        out.write("# 原始抓取数据（JSONL -> Markdown）\n\n")
        out.write("## 元信息\n")
        out.write(f"- 生成时间(UTC): `{generated_at}`\n")
        out.write(f"- 输入文件: `{src_path}`\n")
        out.write(f"- 有效记录数: `{len(records)}`\n")
        out.write(f"- 无效行数: `{len(bad_lines)}`\n")
        out.write(f"- 成功记录: `{ok_count}`\n")
        out.write(f"- 失败记录: `{fail_count}`\n")
        if platform_counts:
            parts = [f"{k}: {v}" for k, v in sorted(platform_counts.items())]
            out.write(f"- 平台分布: `{'; '.join(parts)}`\n")
        out.write("\n")

        if bad_lines:
            out.write("## 无效行\n")
            for line_no, reason in bad_lines:
                out.write(f"- line {line_no}: {md_escape(reason)}\n")
            out.write("\n")

        out.write("## 原始记录\n\n")
        for idx, rec in enumerate(records, start=1):
            platform = rec.get("platform", "")
            endpoint = rec.get("endpoint", "")
            keyword = rec.get("keyword", "")
            collected_at = rec.get("collected_at", "")
            response = rec.get("response", {})
            ok = response.get("ok") if isinstance(response, dict) else None
            status_code = response.get("status_code") if isinstance(response, dict) else None

            out.write(f"### {idx}. `{md_escape(str(platform))}` | `{md_escape(str(endpoint))}`\n")
            out.write(f"- keyword: `{md_escape(str(keyword))}`\n")
            out.write(f"- collected_at: `{md_escape(str(collected_at))}`\n")
            out.write(f"- response_ok: `{ok}`\n")
            out.write(f"- status_code: `{status_code}`\n\n")

            out.write("#### 原始记录(JSON)\n")
            out.write("```json\n")
            out.write(json.dumps(rec, ensure_ascii=False, indent=2))
            out.write("\n```\n\n")


def main() -> int:
    args = parse_args()
    input_path = Path(args.input)
    output_path = Path(args.output)

    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    records, bad_lines = load_records(input_path)
    write_md(output_path, input_path, records, bad_lines)
    print(f"records={len(records)} bad_lines={len(bad_lines)} output={output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
