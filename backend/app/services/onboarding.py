"""Onboarding answers and the evidence gaps they leave behind.

Skipped and not-yet-answered fields are both listed. A later Growth Score
should treat either one as a missing input that lowers confidence. This
module only describes the gap. It does not compute a score.
"""

from __future__ import annotations

from app import reference


def steps() -> list[str]:
    return list(reference.onboarding_file()["steps"])


def limits() -> dict:
    return dict(reference.onboarding_file()["evidence_limits"])


def next_step(answers: dict) -> str:
    for step in steps():
        if step not in answers:
            return step
    return "done"


def market_is_set(config: dict | None) -> bool:
    config = config or {}
    return bool(config.get("country") and config.get("currency") and config.get("timezone"))


def evidence_gaps(
    answers: dict,
    *,
    menu_count: int,
    bill_count: int,
    config: dict | None,
) -> list[dict]:
    """Gaps the Today screen shows, and that the Growth Score should cite."""
    config = config or {}
    text = limits()
    gaps = []

    def add(field: str, status: str) -> None:
        gaps.append(
            {
                "field": field,
                "status": status,
                "limits": text.get(field, "This input is missing."),
                "source": "onboarding",
                "confidence_effect": "lowers",
            }
        )

    if market_is_set(config):
        pass
    else:
        state = answers.get("market") or {}
        add("market", state.get("status") or "missing")
    if not config.get("festival_set_id"):
        add("festival_set", "missing" if market_is_set(config) else (answers.get("market") or {}).get("status") or "missing")

    if menu_count <= 0:
        state = answers.get("menu") or {}
        add("menu", state.get("status") or "missing")
    for field in ("average_bill", "seating", "service_mix", "peak_days", "goal", "monthly_budget"):
        state = answers.get(field)
        if not state or state.get("status") != "answered":
            add(field, (state or {}).get("status") or "missing")
    if bill_count <= 0:
        state = answers.get("pos_csv") or {}
        add("pos_csv", state.get("status") or "missing")
    return gaps
