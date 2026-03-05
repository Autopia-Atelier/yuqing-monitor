import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class JustOneApiConfig:
    base_url: str
    token: str
    timeout: int = 15
    max_retries: int = 3
    backoff_base: int = 1


def load_justoneapi_config() -> JustOneApiConfig:
    load_dotenv()

    base_url = os.getenv("JUSTONEAPI_BASE_URL", "https://api.justoneapi.com").rstrip("/")
    token = os.getenv("JUSTONEAPI_TOKEN", "").strip()
    timeout = int(os.getenv("JUSTONEAPI_TIMEOUT", "15"))
    max_retries = int(os.getenv("JUSTONEAPI_MAX_RETRIES", "3"))
    backoff_base = int(os.getenv("JUSTONEAPI_BACKOFF_BASE", "1"))

    if not token:
        raise ValueError("Missing JUSTONEAPI_TOKEN. Set it in .env or environment variables.")

    return JustOneApiConfig(
        base_url=base_url,
        token=token,
        timeout=timeout,
        max_retries=max_retries,
        backoff_base=backoff_base,
    )
