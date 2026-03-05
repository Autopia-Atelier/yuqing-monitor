import os
import json
from dataclasses import dataclass
from typing import Any, Dict, Optional

import requests
from dotenv import load_dotenv


@dataclass(frozen=True)
class DeepSeekConfig:
    base_url: str
    api_key: str
    model: str
    timeout: int


def load_deepseek_config() -> DeepSeekConfig:
    load_dotenv()
    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip()
    timeout = int(os.getenv("DEEPSEEK_TIMEOUT", "15"))
    if not api_key:
        raise ValueError("Missing DEEPSEEK_API_KEY")
    return DeepSeekConfig(base_url=base_url, api_key=api_key, model=model, timeout=timeout)


class DeepSeekClient:
    def __init__(self, config: DeepSeekConfig) -> None:
        self._config = config
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Accept": "application/json",
                "Authorization": f"Bearer {config.api_key}",
            }
        )

    def _chat_json(self, messages: Any) -> Optional[Dict[str, Any]]:
        url = f"{self._config.base_url}/v1/chat/completions"
        body = {
            "model": self._config.model,
            "messages": messages,
            "temperature": 0,
        }
        resp = self._session.post(url, json=body, timeout=self._config.timeout)
        if resp.status_code != 200:
            return None
        data = resp.json()
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        try:
            return json.loads(content)
        except Exception:
            return None

    def classify_sentiment(self, text: str) -> Optional[Dict[str, Any]]:
        messages = [
            {"role": "system", "content": "你是中文情感分类器。仅输出JSON，包含label(positive|neutral|negative)、score(0到1)、reason(简述)。"},
            {"role": "user", "content": text},
        ]
        return self._chat_json(messages)

    def classify_rhetoric(self, text: str) -> Optional[Dict[str, Any]]:
        messages = [
            {
                "role": "system",
                "content": (
                    "你是中文语义与修辞识别器。对输入全文进行判定，严格输出JSON："
                    "{\"label\":\"positive|neutral|negative\",\"score\":0..1,"
                    "\"rhetoric\":[\"sarcasm\",\"irony\",\"ridicule\",\"yin_yang\",\"satire\",\"sensational\",\"accusation\",\"risk_alert\",\"clickbait\",\"neutral\"],"
                    "\"stance\":\"support|oppose|mixed|informational\",\"certainty\":\"high|medium|low\",\"negation_flipped\":true|false,\"reason\":\"简述\"}"
                ),
            },
            {"role": "user", "content": text},
        ]
        return self._chat_json(messages)
