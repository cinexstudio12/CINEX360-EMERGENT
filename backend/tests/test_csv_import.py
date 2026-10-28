"""CSV mapping, money, dates, dedupe and phone consent."""

from app.services.csv_import import (
    hash_phone,
    parse_bill_datetime,
    parse_csv_text,
    parse_money,
    plan_import,
    suggest_mapping,
)
from app import reference


SAMPLE = """\
Bill No,Bill Date,Grand Total,Pax,Items,Customer Phone
B1001,2026-10-01 13:04,840.00,2,Masala Dosa; Filter Coffee,9876543210
B1002,2026-10-01 19:40,260.50,1,Filter Coffee,
B1001,2026-10-03 10:00,10.00,1,Chai,9876543210
"""


def _plan(text, consent=None, existing=None, date_order="DMY", currency="INR", timezone_name="Asia/Kolkata"):
    headers, rows = parse_csv_text(text)
    mapping = suggest_mapping(headers, reference.column_synonyms())
    return mapping, plan_import(
        rows,
        mapping,
        outlet_id="outlet-1",
        existing_keys=existing or set(),
        date_order=date_order,
        timezone_name=timezone_name,
        outlet_currency=currency,
        consent_basis=consent,
        pepper="pepper",
        import_id="imp-1",
    )


def test_headers_are_suggested_without_a_code_change_for_this_export():
    mapping, plan = _plan(SAMPLE)
    assert mapping["bill_datetime"] == "Bill Date"
    assert mapping["bill_total"] == "Grand Total"
    assert mapping["bill_id"] == "Bill No"
    assert mapping["covers"] == "Pax"
    assert mapping["phone"] == "Customer Phone"
    assert len(plan.bills) == 2
    assert plan.skipped_duplicates == 1  # the second B1001 inside the same file


def test_reupload_does_not_double_count():
    _, first = _plan(SAMPLE)
    keys = {bill["dedupe_key"] for bill in first.bills}
    _, second = _plan(SAMPLE, existing=keys)
    assert second.bills == []
    assert second.skipped_duplicates == 3


def test_phone_raw_is_stored_only_with_a_consent_basis():
    _, hidden = _plan(SAMPLE, consent=None)
    first = next(bill for bill in hidden.bills if bill["bill_id"] == "B1001")
    assert first["customer_phone_hash"]
    assert first["customer_phone_raw"] is None
    assert first["consent_basis"] is None
    assert "9876543210" not in str(first)
    _, shown = _plan(SAMPLE, consent="owner_confirmed_pos_consent")
    visible = next(bill for bill in shown.bills if bill["bill_id"] == "B1001")
    assert visible["customer_phone_raw"] == "9876543210"
    assert visible["customer_phone_hash"] == hash_phone("9876543210", "pepper")
    # A row with no phone does not grow a consent flag.
    second = next(bill for bill in shown.bills if bill["bill_id"] == "B1002")
    assert second["customer_phone_raw"] is None
    assert second["consent_basis"] is None


def test_currency_falls_back_to_the_outlet_and_stays_empty_when_unset():
    _, with_currency = _plan(SAMPLE, currency="SGD")
    assert with_currency.bills[0]["currency"] == "SGD"
    _, without = _plan(SAMPLE, currency=None)
    assert without.bills[0]["currency"] is None


def test_slash_dates_wait_for_the_outlet_date_order():
    text = "When,Amount\n01/10/2026 13:04,10.00\n"
    headers, rows = parse_csv_text(text)
    mapping = {"bill_datetime": "When", "bill_total": "Amount"}
    refused = plan_import(
        rows,
        mapping,
        outlet_id="outlet-1",
        existing_keys=set(),
        date_order=None,
        timezone_name=None,
        outlet_currency=None,
        consent_basis=None,
        pepper="pepper",
        import_id="imp",
    )
    assert refused.bills == []
    assert "date order" in refused.failures[0].error
    dmy = parse_bill_datetime("01/10/2026 13:04", "DMY")
    mdy = parse_bill_datetime("01/10/2026 13:04", "MDY")
    assert dmy.month == 10 and dmy.day == 1
    assert mdy.month == 1 and mdy.day == 10
    # ISO never depends on date order.
    iso = parse_bill_datetime("2026-10-01 13:04", None)
    assert (iso.year, iso.month, iso.day, iso.hour) == (2026, 10, 1, 13)


def test_money_strips_symbols_and_thousands_separators():
    assert parse_money("₹1,240.50") == parse_money("1240.50")
    assert parse_money("S$8.5") == parse_money("8.50")
    assert str(parse_money("840")) == "840.00"


def test_utc_is_filled_only_when_the_outlet_has_a_timezone():
    _, planned = _plan(SAMPLE, timezone_name=None)
    assert planned.bills[0]["bill_datetime_utc"] is None
    assert planned.bills[0]["bill_datetime"] == "2026-10-01T13:04:00"
    _, zoned = _plan(SAMPLE, timezone_name="Asia/Kolkata")
    assert zoned.bills[0]["bill_datetime_utc"].startswith("2026-10-01T07:34:00")
