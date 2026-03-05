from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from collector.config import TikHubConfig


class SdkTikHubProvider:
    def __init__(self, config: TikHubConfig) -> None:
        sdk_root = Path(__file__).resolve().parents[2] / "TikHub-API-Python-SDK-V2-main"
        if str(sdk_root) not in sys.path:
            sys.path.insert(0, str(sdk_root))

        import tikhub_sdk_v2  # type: ignore

        self._config = config
        self._sdk = tikhub_sdk_v2
        self._sdk_config = tikhub_sdk_v2.Configuration(host=config.base_url)
        self._sdk_config.access_token = f"Bearer {config.token}"
        self._client = tikhub_sdk_v2.ApiClient(self._sdk_config)

    def get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        params = params or {}
        try:
            raw_resp = self._client.call_api(
                resource_path=path,
                method="GET",
                query_params=list(params.items()),
                _preload_content=False,
                _request_timeout=self._config.timeout,
            )
            status_code = getattr(raw_resp, "status", None)
            payload = self._safe_json_bytes(getattr(raw_resp, "data", b""))
            return {
                "ok": bool(status_code and int(status_code) < 400),
                "status_code": int(status_code) if status_code is not None else None,
                "data": payload,
                "url": f"{self._config.base_url}{path}",
            }
        except Exception as exc:
            return {
                "ok": False,
                "status_code": None,
                "error": str(exc),
                "url": f"{self._config.base_url}{path}",
            }

    @staticmethod
    def _safe_json_bytes(data: Any) -> Any:
        if data is None:
            return {}
        if isinstance(data, (bytes, bytearray)):
            text = data.decode("utf-8", errors="replace")
        else:
            text = str(data)
        text = text.strip()
        if not text:
            return {}
        try:
            return json.loads(text)
        except Exception:
            return {"raw_text": text}

