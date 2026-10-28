"""Append-only audit rows.

Every approve, edit, skip and execute goes through here, including blocked
attempts, so the log shows what was refused as well as what was allowed.
Settings changes and pause/resume are recorded too.
"""

from __future__ import annotations

import uuid

from app.services.clock import utcnow


async def write_audit(
    repo,
    *,
    outlet_id: str,
    user: dict,
    action: str,
    entity_type: str,
    entity_id: str,
    detail: dict | str | None,
    outcome: str,
    reasons: list[str] | None = None,
) -> dict:
    doc = {
        "id": str(uuid.uuid4()),
        "outlet_id": outlet_id,
        "actor_user_id": user["id"],
        "actor_name": user.get("name") or "",
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "detail": detail if detail is not None else {},
        "outcome": outcome,
        "reasons": reasons or [],
        "created_at": utcnow().isoformat(),
    }
    await repo.insert("audit_log", doc)
    return doc
