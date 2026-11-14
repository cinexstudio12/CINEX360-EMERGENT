"""Unit tests for campaign messages, audiences, control groups, quiet-hours vouchers, ad imports and report dates."""
import random
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

import ads
import campaigns
import offers
import reports

SG = timezone(timedelta(hours=8))


# --- Messages -------------------------------------------------------------------

def test_render_fills_placeholders_and_keeps_unknown_ones():
    v = SimpleNamespace(code="K7XQ2M", token="tok", expires_at=datetime(2026, 11, 9, 4, tzinfo=timezone.utc))
    offer = {"title": "15% off", "expiry_days": 14}
    text = campaigns.render("Hi {first_name}, {offer} at {business}. Code {code} by {expiry}: {link} {unknown}",
                            first_name="Mei", business="Kopi Corner", offer=offer, voucher=v)
    assert text.startswith("Hi Mei, 15% off (valid 14 days) at Kopi Corner. Code K7XQ2M by 9 Nov: ")
    assert text.endswith("/v/tok {unknown}")
    assert campaigns.render("Hi {first_name}", first_name=None, business="B") == "Hi there"


def test_message_with_broken_braces_is_rejected():
    base = {"name": "x", "channel": "sms", "message": "Hi {first_name"}
    with pytest.raises(ValidationError, match="curly brackets"):
        campaigns.CampaignIn.model_validate(base)
    campaigns.CampaignIn.model_validate(base | {"message": "Hi {first_name}"})


def test_opt_out_footer():
    cid = uuid.uuid4()
    assert campaigns.with_opt_out("Hi", "sms", cid).endswith("Reply STOP to opt out.")
    assert "/unsubscribe/" in campaigns.with_opt_out("Hi", "email", cid)


def test_unsubscribe_token_round_trip_and_tamper():
    cid = uuid.uuid4()
    t = campaigns.unsubscribe_token(cid, "email")
    assert campaigns.read_unsubscribe_token(t) == (cid, "email")
    for bad in (t[:-1] + ("0" if t[-1] != "0" else "1"), t.replace("email", "sms"), "garbage", f"{uuid.uuid4()}.email.{t.split('.')[2]}"):
        with pytest.raises(ValueError):
            campaigns.read_unsubscribe_token(bad)


def test_templates_are_valid_campaigns():
    for kind in campaigns.TEMPLATES:
        t = campaigns._template(kind)
        campaigns.CampaignIn.model_validate({k: v for k, v in t.items() if k in campaigns.CampaignIn.model_fields})
        campaigns.Audience.model_validate(t["audience"])


# --- Audience and control groups ------------------------------------------------------

@pytest.mark.parametrize("bday,today,within,ok", [
    (date(1990, 11, 1), date(2026, 10, 27), 7, True),
    (date(1990, 10, 27), date(2026, 10, 27), 0, True),
    (date(1990, 11, 5), date(2026, 10, 27), 7, False),
    (date(1990, 1, 2), date(2026, 12, 29), 7, True),   # across the new year
    (date(1992, 2, 29), date(2027, 2, 25), 7, True),   # leap-day birthday in a non-leap year
    (None, date(2026, 10, 27), 7, False),
])
def test_birthday_soon(bday, today, within, ok):
    assert campaigns.birthday_soon(bday, today, within) is ok


def test_control_group_split():
    people = [(i, f"+65900000{i:02d}", None) for i in range(40)]
    send, hold = campaigns.split_control(people, 10, random.Random(1))
    assert len(hold) == 4 and len(send) == 36 and not set(send) & set(hold)
    assert sorted(send + hold) == people
    # Too small to measure, or turned off: everyone gets it
    assert campaigns.split_control(people[:10], 10) == (people[:10], [])
    assert campaigns.split_control(people, 0) == (people, [])


def test_lift_interval():
    lo, hi = campaigns.lift_interval(36, 200, 6, 100)  # 18% vs 6%
    assert lo > 0 and hi < 0.25 and lo < 0.12 < hi
    lo, hi = campaigns.lift_interval(3, 20, 1, 10)  # tiny groups: can't tell
    assert lo < 0
    assert campaigns.lift_interval(1, 0, 1, 10) is None


# --- Quiet-hours vouchers ---------------------------------------------------------

def test_offer_time_validation():
    base = {"title": "S$5 off", "discount_type": "amount", "discount_value": 5}
    offers.Offer.model_validate(base | {"valid_days": [0, 1], "valid_from": "14:00", "valid_to": "17:00"})
    for bad in ({"valid_days": []}, {"valid_days": [7]}, {"valid_from": "14:00"}, {"valid_from": "17:00", "valid_to": "14:00"},
                {"valid_from": "25:00", "valid_to": "26:00"}):
        with pytest.raises(ValidationError):
            offers.Offer.model_validate(base | bad)


def test_check_times():
    t = {"days": [0, 1, 2, 3], "from": "14:00", "to": "17:00"}
    tue_3pm = datetime(2026, 10, 27, 15, 0, tzinfo=SG)
    offers.check_times(t, tue_3pm)
    with pytest.raises(ValueError, match="only valid Mon-Thu 14:00-17:00"):
        offers.check_times(t, tue_3pm.replace(hour=18))
    with pytest.raises(ValueError):
        offers.check_times(t, datetime(2026, 10, 31, 15, 0, tzinfo=SG))  # Saturday
    offers.check_times(None, tue_3pm)
    offers.check_times({"days": None, "from": "14:00", "to": "17:00"}, tue_3pm)


def test_describe_includes_times():
    o = {"title": "S$5 off", "expiry_days": 21, "valid_days": [0, 1, 2, 3], "valid_from": "14:00", "valid_to": "17:00"}
    assert offers.describe(o) == "S$5 off (valid 21 days, Mon-Thu 14:00-17:00)"
    assert offers.describe_times({"days": [5, 6], "from": None, "to": None}) == "Sat, Sun"


# --- Ad spend imports -------------------------------------------------------------

META = """Ad performance report
Campaign name,Reporting starts,Reporting ends,Amount spent (SGD),Impressions,Link clicks
IG Oct Promo,2026-10-01,2026-10-01,"1,020.50",12000,340
IG Oct Promo,2026-10-02,2026-10-02,15.25,900,
Total,,,"1,035.75",,
"""

GOOGLE = """Day,Campaign,Cost,Clicks,Impr.
"Oct 1, 2026",Search - Brand,S$12.30,40,800
bad row,Search - Brand,abc,1,1
"""


def test_parse_meta_export():
    rows, problems = ads.parse_csv(META, "meta")
    assert problems == []
    assert rows[0] == {"spend_date": date(2026, 10, 1), "amount": Decimal("1020.50"), "campaign_name": "IG Oct Promo",
                       "ref": "ig_oct_promo", "clicks": 340, "impressions": 12000, "platform": "meta"}
    assert rows[1]["clicks"] is None and len(rows) == 2


def test_parse_google_export():
    rows, problems = ads.parse_csv(GOOGLE, "google")
    assert rows[0]["spend_date"] == date(2026, 10, 1) and rows[0]["amount"] == Decimal("12.30") and rows[0]["ref"] == "search_-_brand"
    assert problems == ["Row 3: couldn't read the date or amount"]


def test_parse_rejects_files_without_spend():
    with pytest.raises(ValueError, match="date and amount"):
        ads.parse_csv("name,phone\nA,1\n", "meta")


def test_normalize_ref_matches_capture_tags():
    assert ads.normalize_ref(" IG Oct Promo! ") == "ig_oct_promo"
    assert ads.normalize_ref("ig_oct") == "ig_oct"
    assert ads.normalize_ref(None) == ""


# --- Report dates -----------------------------------------------------------------

def test_month_bounds():
    assert reports.month_bounds("2026-10") == (date(2026, 10, 1), date(2026, 11, 1))
    assert reports.month_bounds("2026-12") == (date(2026, 12, 1), date(2027, 1, 1))
    with pytest.raises(Exception):
        reports.month_bounds("October")
    assert reports.previous_month(date(2026, 1, 1)) == "2025-12"
    assert reports.sg_midnight(date(2026, 10, 1)) == datetime(2026, 9, 30, 16, tzinfo=timezone.utc)
