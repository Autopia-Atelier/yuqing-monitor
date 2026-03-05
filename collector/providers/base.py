from __future__ import annotations

from typing import Any, Dict, Optional, Protocol


class TikHubProvider(Protocol):
    def get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        ...

