from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

from collector.path_manager import DEFAULT_PROJECT_ROOT, ensure_project_layout


def _to_yaml_lines(value: Any, indent: int = 0) -> list[str]:
    pad = "  " * indent
    if isinstance(value, dict):
        lines: list[str] = []
        for k, v in value.items():
            key = str(k)
            if isinstance(v, (dict, list)):
                lines.append(f"{pad}{key}:")
                lines.extend(_to_yaml_lines(v, indent + 1))
            else:
                lines.append(f"{pad}{key}: {_yaml_scalar(v)}")
        return lines
    if isinstance(value, list):
        lines = []
        for item in value:
            if isinstance(item, (dict, list)):
                lines.append(f"{pad}-")
                lines.extend(_to_yaml_lines(item, indent + 1))
            else:
                lines.append(f"{pad}- {_yaml_scalar(item)}")
        return lines
    return [f"{pad}{_yaml_scalar(value)}"]


def _yaml_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"'


def append_run_record(
    project: str,
    record: Dict[str, Any],
    project_root: Path = DEFAULT_PROJECT_ROOT,
) -> Path:
    paths = ensure_project_layout(project=project, project_root=project_root)
    index_path = paths.meta / "runs.jsonl"

    row: Dict[str, Any] = dict(record)
    row.setdefault("project", paths.project)
    row.setdefault("recorded_at", datetime.now(timezone.utc).isoformat())

    with index_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return index_path


def upsert_project_meta(
    project: str,
    meta: Dict[str, Any],
    project_root: Path = DEFAULT_PROJECT_ROOT,
) -> Path:
    paths = ensure_project_layout(project=project, project_root=project_root)
    meta_path = paths.meta / "project.yaml"

    payload = dict(meta)
    payload.setdefault("project", paths.project)
    payload.setdefault("updated_at", datetime.now(timezone.utc).isoformat())
    yaml_text = "\n".join(_to_yaml_lines(payload)) + "\n"
    meta_path.write_text(yaml_text, encoding="utf-8")
    return meta_path
