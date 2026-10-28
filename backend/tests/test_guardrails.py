"""Advisor mode, pause, approval and draft guardrails."""

from datetime import time

from app import reference
from app.services.executor import decide
from app.services.guardrails import draft_violations, posting_block_reason
from app.services.onboarding import evidence_gaps


def _settings(**overrides):
    base = {
        "mode": "copilot",
        "paused": False,
        "max_discount_pct": 15,
        "banned_words": ["lottery"],
        "banned_claims": ["free meal"],
        "posting_hours": None,
    }
    base.update(overrides)
    return base


def test_advisor_and_pause_block_execution_even_with_approval():
    policy = reference.guardrail_file()
    advisor = decide(
        "execute",
        _settings(mode="advisor"),
        has_approval=True,
        now_local=time(10, 0),
        draft_text="See you tomorrow.",
        policy=policy,
    )
    assert advisor["outcome"] == "blocked"
    assert "advisor_mode" in advisor["reasons"]
    paused = decide(
        "execute",
        _settings(paused=True),
        has_approval=True,
        now_local=time(10, 0),
        draft_text="See you tomorrow.",
        policy=policy,
    )
    assert "paused" in paused["reasons"]


def test_execute_needs_an_approval_record_and_a_clean_draft():
    policy = reference.guardrail_file()
    missing = decide(
        "execute",
        _settings(),
        has_approval=False,
        now_local=time(10, 0),
        draft_text="See you tomorrow.",
        policy=policy,
    )
    assert missing["outcome"] == "blocked"
    assert "missing_approval" in missing["reasons"]
    allowed = decide(
        "execute",
        _settings(),
        has_approval=True,
        now_local=time(10, 0),
        draft_text="See you tomorrow.",
        policy=policy,
    )
    assert allowed["outcome"] == "allowed"
    assert allowed["reasons"] == []


def test_refunds_bookings_and_discounts_over_the_cap_are_blocked():
    policy = reference.guardrail_file()
    settings = _settings()
    refund = draft_violations("We will refund the bill.", settings, policy)
    assert any("refund" in item.lower() for item in refund)
    booking = draft_violations("This is a guaranteed reservation.", settings, policy)
    assert booking
    over = draft_violations("Show this for 20% off.", settings, policy)
    assert any("20%" in item for item in over)
    within = draft_violations("Show this for 10% off.", settings, policy)
    assert within == []
    unset = draft_violations("Show this for 5% off.", _settings(max_discount_pct=None), policy)
    assert unset
    owner = draft_violations("Win a lottery tonight.", settings, policy)
    assert any("lottery" in item.lower() for item in owner)
    # Approve is refused so the bad draft never becomes the approval record.
    refused = decide(
        "approve",
        settings,
        has_approval=False,
        now_local=time(10, 0),
        draft_text="Full refund today.",
        policy=policy,
    )
    assert refused["outcome"] == "blocked"


def test_posting_hours_use_the_clock_they_are_given():
    hours = {"start": "09:00", "end": "21:00"}
    assert posting_block_reason(hours, time(12, 0)) is None
    assert posting_block_reason(hours, time(22, 0)) == "outside_posting_hours"
    assert posting_block_reason(hours, None) == "timezone_unset"
    assert posting_block_reason(None, None) is None
    overnight = {"start": "22:00", "end": "02:00"}
    assert posting_block_reason(overnight, time(23, 0)) is None
    assert posting_block_reason(overnight, time(1, 0)) is None
    assert posting_block_reason(overnight, time(12, 0)) == "outside_posting_hours"


def test_skipped_answers_are_evidence_gaps():
    gaps = evidence_gaps(
        {
            "market": {"status": "skipped", "value": None},
            "average_bill": {"status": "skipped", "value": None},
            "seating": {"status": "answered", "value": 40},
        },
        menu_count=0,
        bill_count=0,
        config={"country": None, "currency": None, "timezone": None, "festival_set_id": None},
    )
    by_field = {gap["field"]: gap for gap in gaps}
    assert by_field["average_bill"]["status"] == "skipped"
    assert by_field["average_bill"]["confidence_effect"] == "lowers"
    assert "seating" not in by_field
    assert by_field["menu"]["status"] == "missing"
    assert by_field["pos_csv"]["status"] == "missing"
    filled = evidence_gaps(
        {"average_bill": {"status": "answered", "value": "450.00"}},
        menu_count=3,
        bill_count=2,
        config={
            "country": "SG",
            "currency": "SGD",
            "timezone": "Asia/Singapore",
            "festival_set_id": "SG-national",
        },
    )
    fields = {gap["field"] for gap in filled}
    assert "menu" not in fields
    assert "pos_csv" not in fields
    assert "market" not in fields
    assert "festival_set" not in fields
    assert "average_bill" not in fields
