import time
from typing import Any, Dict, Optional

import requests

from collector.justoneapi_config import JustOneApiConfig


class ZhihuJustOneApiClient:
    def __init__(self, config: JustOneApiConfig) -> None:
        self._config = config
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Accept": "application/json",
                "User-Agent": "yuqing-monitor/0.1",
            }
        )

    def get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = "{}{}".format(self._config.base_url, path)
        merged = dict(params or {})
        merged["token"] = self._config.token

        last_error: Optional[Exception] = None
        for attempt in range(self._config.max_retries + 1):
            try:
                resp = self._session.get(url, params=merged, timeout=self._config.timeout)
                if resp.status_code >= 500:
                    resp.raise_for_status()
                return {
                    "ok": resp.ok,
                    "status_code": resp.status_code,
                    "data": self._safe_json(resp),
                    "url": resp.url,
                }
            except requests.RequestException as exc:
                last_error = exc
                if attempt >= self._config.max_retries:
                    break
                delay = self._config.backoff_base * (2**attempt)
                time.sleep(delay)

        return {
            "ok": False,
            "status_code": None,
            "error": str(last_error) if last_error else "Unknown request error",
            "url": url,
            "params": merged,
        }

    @staticmethod
    def _safe_json(resp: requests.Response) -> Any:
        try:
            return resp.json()
        except ValueError:
            return {"raw_text": resp.text}
