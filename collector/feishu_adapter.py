from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional


EVENT_TYPES = {
    "crawl_completed",
    "validation_failed",
    "cost_threshold_exceeded",
}
TEMPLATE_VERSION = "v1.0.0"


@dataclass(frozen=True)
class FeishuEvent:
    project: str
    run_id: str
    event_type: str
    status: str
    summary: Dict[str, Any]
    cost: Optional[Dict[str, Any]] = None


def idempotency_key(project: str, run_id: str, event_type: str) -> str:
    raw = f"{project}:{run_id}:{event_type}".encode("utf-8")
    return hashlib.sha1(raw).hexdigest()


def to_payload(event: FeishuEvent) -> Dict[str, Any]:
    if event.event_type not in EVENT_TYPES:
        raise ValueError(f"unsupported event_type: {event.event_type}")

    now_iso = datetime.now(timezone.utc).isoformat()
    return {
        "template_version": TEMPLATE_VERSION,
        "event_type": event.event_type,
        "project": event.project,
        "run_id": event.run_id,
        "status": event.status,
        "summary": event.summary,
        "cost": event.cost or {},
        "idempotency_key": idempotency_key(event.project, event.run_id, event.event_type),
        "generated_at": now_iso,
    }


def render_text(payload: Dict[str, Any]) -> str:
    summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    cost = payload.get("cost") if isinstance(payload.get("cost"), dict) else {}
    return (
        f"[舆情系统] {payload.get('event_type')}\n"
        f"project={payload.get('project')} run_id={payload.get('run_id')} status={payload.get('status')}\n"
        f"summary={summary}\n"
        f"cost={cost}\n"
        f"idempotency_key={payload.get('idempotency_key')}"
    )
