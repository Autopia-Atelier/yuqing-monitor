from typing import Any, Dict, Optional

from collector.config import TikHubConfig
from collector.providers.base import TikHubProvider
from collector.providers.factory import create_tikhub_provider


class TikHubClient:
    def __init__(self, config: TikHubConfig) -> None:
        self._provider: TikHubProvider = create_tikhub_provider(config)

    def get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return self._provider.get(path=path, params=params)
