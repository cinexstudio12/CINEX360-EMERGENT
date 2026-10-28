"""The gate every later send, post and reply must pass.

Sprint 1 has no scheduler and no live channel. The decision endpoint calls
`decide` so the rule is real and tested:

- Advisor mode never executes. The owner can still record a decision.
- Pause blocks execution. It is the emergency stop.
- Execute requires an earlier approve for the same entity.
- Guardrails and posting hours are checked before execute and before approve
  when a draft is attached.

F9, F11, F13 and F15 should call `decide` (or `execution_block_reasons`)
and refuse to run when the outcome is blocked. Do not add a second check
with its own copy of these rules.
"""

from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

from app.services.guardrails import draft_violations, posting_block_reason

DECISIONS = ("approve", "edit", "skip", "execute")


def local_time(now_utc: datetime, timezone_name: str | None) -> time | None:
    if not timezone_name:
        return None
    return now_utc.astimezone(ZoneInfo(timezone_name)).time().replace(microsecond=0)


def execution_block_reasons(
    settings: dict,
    *,
    has_approval: bool,
    now_local: time | None,
    draft_text: str | None,
    policy: dict,
) -> list[str]:
    reasons: list[str] = []
    if settings.get("paused"):
        reasons.append("paused")
    if settings.get("mode") != "copilot":
        reasons.append("advisor_mode")
    if not has_approval:
        reasons.append("missing_approval")
    hours_reason = posting_block_reason(settings.get("posting_hours"), now_local)
    if hours_reason:
        reasons.append(hours_reason)
    reasons.extend(draft_violations(draft_text or "", settings, policy))
    return reasons


def decide(
    action: str,
    settings: dict,
    *,
    has_approval: bool,
    now_local: time | None,
    draft_text: str | None,
    policy: dict,
) -> dict:
    """Return outcome 'recorded' or 'blocked', plus reasons.

    approve / edit / skip are records. They do not execute.
    approve is blocked when the attached draft fails guardrails, so a bad
    draft never becomes the approval that execute looks for.
    """
    if action not in DECISIONS:
        return {"outcome": "blocked", "reasons": ["unknown_action"]}
    violations = draft_violations(draft_text or "", settings, policy) if draft_text else []
    if action in {"edit", "skip"}:
        return {"outcome": "recorded", "reasons": []}
    if action == "approve":
        if violations:
            return {"outcome": "blocked", "reasons": violations}
        return {"outcome": "recorded", "reasons": []}
    reasons = execution_block_reasons(
        settings,
        has_approval=has_approval,
        now_local=now_local,
        draft_text=draft_text,
        policy=policy,
    )
    if reasons:
        return {"outcome": "blocked", "reasons": reasons}
    return {"outcome": "allowed", "reasons": []}
