import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class TikHubConfig:
    base_url: str
    token: str
    timeout: int = 15
    max_retries: int = 3
    backoff_base: int = 1
    provider: str = "http"
    sdk_enabled: bool = False


def load_config() -> TikHubConfig:
    load_dotenv()
    base_url = os.getenv("TIKHUB_BASE_URL", "https://api.tikhub.io").rstrip("/")
    token = os.getenv("TIKHUB_TOKEN", "").strip()
    timeout = int(os.getenv("TIKHUB_TIMEOUT", "15"))
    max_retries = int(os.getenv("TIKHUB_MAX_RETRIES", "3"))
    backoff_base = int(os.getenv("TIKHUB_BACKOFF_BASE", "1"))
    provider = os.getenv("TIKHUB_PROVIDER", "http").strip().lower() or "http"
    sdk_enabled = os.getenv("TIKHUB_SDK_ENABLED", "0").strip() in {"1", "true", "True"}

    if not token:
        raise ValueError("Missing TIKHUB_TOKEN. Set it in .env or environment variables.")

    return TikHubConfig(
        base_url=base_url,
        token=token,
        timeout=timeout,
        max_retries=max_retries,
        backoff_base=backoff_base,
        provider=provider,
        sdk_enabled=sdk_enabled,
    )
