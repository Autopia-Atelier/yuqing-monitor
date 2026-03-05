from __future__ import annotations

from collector.config import TikHubConfig
from collector.providers.base import TikHubProvider
from collector.providers.http_provider import HttpTikHubProvider


def create_tikhub_provider(config: TikHubConfig) -> TikHubProvider:
    provider = (config.provider or "http").strip().lower()
    if provider == "sdk" or config.sdk_enabled:
        try:
            from collector.providers.sdk_provider import SdkTikHubProvider

            return SdkTikHubProvider(config)
        except Exception:
            # Soft fallback for local dev where sdk package is unavailable.
            return HttpTikHubProvider(config)
    return HttpTikHubProvider(config)

