import csv
from pathlib import Path
from typing import List, Optional


TRUE_VALUES = {"1", "true", "yes", "y", "on"}


def _to_bool(value: str) -> bool:
    return value.strip().lower() in TRUE_VALUES


def load_keywords(csv_path: Path, limit: Optional[int] = None) -> List[str]:
    if not csv_path.exists():
        raise FileNotFoundError(f"Keyword CSV not found: {csv_path}")

    keywords: List[str] = []
    seen: set[str] = set()

    with csv_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            keyword = (row.get("keyword") or "").strip()
            enabled = _to_bool(row.get("enabled", "true"))
            if not keyword or not enabled:
                continue
            key = keyword.lower()
            if key in seen:
                continue
            seen.add(key)
            keywords.append(keyword)
            if limit is not None and len(keywords) >= limit:
                break

    return keywords
