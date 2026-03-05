import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Mapping, Any

from collector.path_manager import resolve_legacy_output_base


def build_output_path(base_dir: Path, project: str = "") -> Path:
    now = datetime.now(timezone.utc)
    day = now.strftime("%Y%m%d")
    ts = now.strftime("%Y%m%d_%H%M%S")
    target_project = (project or os.getenv("YQ_PROJECT", "evomap")).strip() or "evomap"
    resolved_base = resolve_legacy_output_base(base_dir=base_dir, project=target_project)
    out_dir = resolved_base / day
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir / f"collect_{ts}.jsonl"


def write_jsonl(path: Path, records: Iterable[Mapping[str, Any]]) -> int:
    count = 0
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1
    return count
