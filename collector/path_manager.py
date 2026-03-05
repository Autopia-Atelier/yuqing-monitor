from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict


DEFAULT_PROJECT_ROOT = Path("data/projects")


@dataclass(frozen=True)
class ProjectPaths:
    project: str
    base: Path
    meta: Path
    raw: Path
    normalized: Path
    review: Path
    llm: Path


def now_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _clean_project_name(project: str) -> str:
    cleaned = "".join(ch for ch in str(project).strip() if ch.isalnum() or ch in {"-", "_"}).lower()
    if not cleaned:
        raise ValueError("Invalid project name: empty after normalization")
    return cleaned


def resolve_project_paths(project: str, project_root: Path = DEFAULT_PROJECT_ROOT) -> ProjectPaths:
    project_name = _clean_project_name(project)
    base = project_root / project_name
    return ProjectPaths(
        project=project_name,
        base=base,
        meta=base / "_meta",
        raw=base / "raw",
        normalized=base / "normalized",
        review=base / "review",
        llm=base / "llm",
    )


def ensure_project_layout(project: str, project_root: Path = DEFAULT_PROJECT_ROOT) -> ProjectPaths:
    paths = resolve_project_paths(project=project, project_root=project_root)
    paths.meta.mkdir(parents=True, exist_ok=True)
    paths.raw.mkdir(parents=True, exist_ok=True)
    paths.normalized.mkdir(parents=True, exist_ok=True)
    paths.review.mkdir(parents=True, exist_ok=True)
    paths.llm.mkdir(parents=True, exist_ok=True)
    return paths


def build_artifact_path(
    project: str,
    platform: str,
    entity: str,
    stage: str,
    run_id: str,
    ext: str,
    project_root: Path = DEFAULT_PROJECT_ROOT,
) -> Path:
    paths = ensure_project_layout(project=project, project_root=project_root)
    stage_map: Dict[str, Path] = {
        "raw": paths.raw,
        "normalized": paths.normalized,
        "review": paths.review,
        "llm": paths.llm,
    }
    if stage not in stage_map:
        raise ValueError(f"Unsupported stage: {stage}")

    day = run_id.split("_", 1)[0]
    out_dir = stage_map[stage] / (platform or "common") / (entity or "unknown") / day
    out_dir.mkdir(parents=True, exist_ok=True)

    suffix = ext[1:] if ext.startswith(".") else ext
    filename = f"{_clean_project_name(project)}_{platform}_{entity}_{stage}_{run_id}.{suffix}"
    return out_dir / filename


def resolve_legacy_output_base(base_dir: Path, project: str, project_root: Path = DEFAULT_PROJECT_ROOT) -> Path:
    """
    Map legacy output roots (data/raw, data/processed, etc.) into project layout.
    Non-legacy paths are returned unchanged.
    """
    norm = str(base_dir).replace("\\", "/").strip()
    if norm.startswith("data/projects/"):
        return base_dir

    paths = ensure_project_layout(project=project, project_root=project_root)
    legacy_map = {
        "data/raw": paths.raw / "legacy" / "collect",
        "data/processed": paths.review / "legacy" / "processed",
        "data/validation": paths.review / "legacy" / "validation",
        "data/normalized": paths.normalized / "legacy" / "normalize",
        "data/task": paths.llm / "legacy" / "task",
    }
    for old, new_root in legacy_map.items():
        if norm == old or norm.startswith(old + "/"):
            tail = norm[len(old) :].lstrip("/").strip()
            return new_root / tail if tail else new_root
    return base_dir
