#!/usr/bin/env python3
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from collector.config import load_config
from collector.path_manager import resolve_legacy_output_base
from collector.tikhub_client import TikHubClient


ENDPOINTS = [
    "/api/v1/xiaohongshu/app/get_note_info",
    "/api/v1/xiaohongshu/app_v2/get_mixed_note_detail",
    "/api/v1/xiaohongshu/app_v2/get_image_note_detail",
    "/api/v1/xiaohongshu/app_v2/get_video_note_detail",
]


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Validate XHS content completeness across detail endpoints")
    p.add_argument("--project", default="evomap", help="Project name")
    p.add_argument(
        "--samples-file",
        default="data/validation/xhs_note_samples_5.json",
        help="JSON file with note_ids",
    )
    p.add_argument(
        "--output-dir",
        default="data/validation/results",
        help="Output directory for validation reports",
    )
    return p.parse_args()


def _now_ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _load_note_ids(path: Path) -> List[str]:
    obj = json.loads(path.read_text(encoding="utf-8"))
    note_ids = obj.get("note_ids", []) if isinstance(obj, dict) else []
    out: List[str] = []
    for x in note_ids:
        s = str(x or "").strip()
        if s:
            out.append(s)
    return out


def _extract_desc(endpoint: str, payload: Any) -> Tuple[str, str]:
    if not isinstance(payload, dict):
        return "", ""

    data_obj = payload.get("data")
    if not isinstance(data_obj, dict):
        return "", ""

    if endpoint == "/api/v1/xiaohongshu/app/get_note_info":
        # data.data[0].note_list[0].desc
        data_list = data_obj.get("data")
        if isinstance(data_list, list) and data_list and isinstance(data_list[0], dict):
            note_list = data_list[0].get("note_list")
            if isinstance(note_list, list) and note_list and isinstance(note_list[0], dict):
                desc = str(note_list[0].get("desc") or "")
                if desc:
                    return desc, "data.data[0].note_list[0].desc"
        return "", ""

    # app_v2 common shapes
    candidates = [
        ("data.desc", data_obj.get("desc")),
        ("data.note_list[0].desc", (data_obj.get("note_list") or [{}])[0].get("desc") if isinstance(data_obj.get("note_list"), list) and data_obj.get("note_list") else None),
        ("data.note.desc", data_obj.get("note", {}).get("desc") if isinstance(data_obj.get("note"), dict) else None),
    ]
    for path, value in candidates:
        text = str(value or "")
        if text:
            return text, path
    return "", ""


def _is_truncated_suspected(text: str) -> bool:
    if not text:
        return True
    stripped = text.strip()
    if len(stripped) < 120:
        return True
    # Simple heuristic: long text without terminal punctuation is suspicious.
    if len(stripped) >= 200 and stripped[-1] not in "。！？!?)）】]#\"”’":
        return True
    return False


def _build_markdown(report: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# XHS 接口能力验证报告（5条样本）")
    lines.append("")
    lines.append(f"- generated_at: `{report['generated_at']}`")
    lines.append(f"- samples: `{report['samples']}`")
    lines.append("")
    lines.append("| endpoint | requests | has_desc | avg_len | truncated_suspected |")
    lines.append("|---|---:|---:|---:|---:|")
    for row in report["summary"]:
        lines.append(
            "| {endpoint} | {requests} | {has_desc} | {avg_len:.1f} | {truncated} |".format(
                endpoint=row["endpoint"],
                requests=row["requests"],
                has_desc=row["has_desc"],
                avg_len=row["avg_len"],
                truncated=row["truncated_suspected"],
            )
        )
    lines.append("")
    lines.append("## 明细")
    lines.append("")
    lines.append("| note_id | endpoint | ok | status | desc_len | desc_path | truncated_suspected |")
    lines.append("|---|---|---|---:|---:|---|---|")
    for d in report["details"]:
        lines.append(
            "| {note_id} | {endpoint} | {ok} | {status} | {desc_len} | {desc_path} | {truncated} |".format(
                note_id=d["note_id"],
                endpoint=d["endpoint"],
                ok=d["ok"],
                status=d["status_code"] if d["status_code"] is not None else "",
                desc_len=d["desc_len"],
                desc_path=d["desc_path"] or "",
                truncated=d["truncated_suspected"],
            )
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    args = parse_args()
    samples_path = resolve_legacy_output_base(Path(args.samples_file), project=args.project)
    output_dir = resolve_legacy_output_base(Path(args.output_dir), project=args.project)
    output_dir.mkdir(parents=True, exist_ok=True)

    note_ids = _load_note_ids(samples_path)
    if not note_ids:
        raise ValueError(f"No note_ids found in {samples_path}")

    client = TikHubClient(load_config())
    details: List[Dict[str, Any]] = []

    for note_id in note_ids:
        for endpoint in ENDPOINTS:
            resp = client.get(endpoint, params={"note_id": note_id})
            desc, desc_path = _extract_desc(endpoint, resp.get("data"))
            details.append(
                {
                    "note_id": note_id,
                    "endpoint": endpoint,
                    "ok": bool(resp.get("ok")),
                    "status_code": resp.get("status_code"),
                    "desc_len": len(desc),
                    "desc_path": desc_path,
                    "truncated_suspected": _is_truncated_suspected(desc),
                }
            )

    summary: List[Dict[str, Any]] = []
    for endpoint in ENDPOINTS:
        rows = [x for x in details if x["endpoint"] == endpoint]
        has_desc = sum(1 for x in rows if x["desc_len"] > 0)
        avg_len = (sum(x["desc_len"] for x in rows) / len(rows)) if rows else 0.0
        truncated = sum(1 for x in rows if x["truncated_suspected"])
        summary.append(
            {
                "endpoint": endpoint,
                "requests": len(rows),
                "has_desc": has_desc,
                "avg_len": avg_len,
                "truncated_suspected": truncated,
            }
        )

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "samples": len(note_ids),
        "note_ids": note_ids,
        "summary": summary,
        "details": details,
    }

    ts = _now_ts()
    json_path = output_dir / f"xhs_interface_validation_{ts}.json"
    md_path = output_dir / f"xhs_interface_validation_{ts}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(_build_markdown(report), encoding="utf-8")

    print(f"samples={len(note_ids)} details={len(details)} json={json_path} md={md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
