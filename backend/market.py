"""Market settings (F2): currency, timezone, phone format and the festival calendar for each country.

Only Singapore for now. Public holidays are MOM's gazetted lists for 2026 and 2027 (Hari Raya dates are
"subject to confirmation" until MOM confirms them); other occasions are dates restaurants commonly promote.
Update the lists each June, when MOM announces the next year's holidays."""
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends

from auth import require_role
import models

router = APIRouter(tags=["market"])

MARKETS = {
    "SG": {
        "code": "SG", "name": "Singapore", "currency": "SGD", "currency_symbol": "S$", "timezone": "Asia/Singapore",
        "phone_region": "SG", "phone_prefix": "+65", "locale": "en-SG", "languages": ["en", "zh", "ms", "ta"],
    },
}
DEFAULT_MARKET = "SG"


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """e.g. the 2nd Sunday of May"""
    d = date(year, month, 1)
    d += timedelta(days=(weekday - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


# key, name, date, kind, tags (who it matters to), lead_days (how early to start promoting), content idea
_FIXED = [
    # MOM gazetted public holidays 2026 (press release 16 Jun 2025)
    ("new-year-2026", "New Year's Day", date(2026, 1, 1), "public_holiday", ["all"], 7, "New year, new favourites: invite regulars back"),
    ("cny-eve-2026", "Chinese New Year's Eve (reunion dinner)", date(2026, 2, 16), "festival", ["chinese", "all"], 35, "Reunion dinner bookings and set menus"),
    ("cny-2026", "Chinese New Year", date(2026, 2, 17), "public_holiday", ["chinese", "all"], 21, "Festive specials, yusheng, opening hours over the holidays"),
    ("hari-raya-puasa-2026", "Hari Raya Puasa", date(2026, 3, 21), "public_holiday", ["malay", "halal"], 14, "Festive dishes and gatherings after Ramadan"),
    ("good-friday-2026", "Good Friday", date(2026, 4, 3), "public_holiday", ["all"], 5, "Long weekend: brunch and family meals"),
    ("labour-day-2026", "Labour Day", date(2026, 5, 1), "public_holiday", ["all"], 5, "Long weekend treat"),
    ("hari-raya-haji-2026", "Hari Raya Haji", date(2026, 5, 27), "public_holiday", ["malay", "halal"], 7, "Festive greetings and family meals"),
    ("vesak-2026", "Vesak Day", date(2026, 5, 31), "public_holiday", ["vegetarian", "chinese"], 7, "Vegetarian specials"),
    ("national-day-2026", "National Day", date(2026, 8, 9), "public_holiday", ["all"], 14, "Local favourites and NDP-watching gatherings"),
    ("deepavali-2026", "Deepavali", date(2026, 11, 8), "public_holiday", ["indian", "all"], 14, "Festive sweets, set menus and greetings"),
    ("christmas-2026", "Christmas Day", date(2026, 12, 25), "public_holiday", ["all"], 30, "Christmas set menus, group bookings, gift vouchers"),
    # MOM gazetted public holidays 2027 (press release 18 Jun 2026)
    ("new-year-2027", "New Year's Day", date(2027, 1, 1), "public_holiday", ["all"], 7, "New year, new favourites: invite regulars back"),
    ("cny-eve-2027", "Chinese New Year's Eve (reunion dinner)", date(2027, 2, 5), "festival", ["chinese", "all"], 35, "Reunion dinner bookings and set menus"),
    ("cny-2027", "Chinese New Year", date(2027, 2, 6), "public_holiday", ["chinese", "all"], 21, "Festive specials, yusheng, opening hours over the holidays"),
    ("hari-raya-puasa-2027", "Hari Raya Puasa", date(2027, 3, 10), "public_holiday", ["malay", "halal"], 14, "Festive dishes and gatherings after Ramadan"),
    ("good-friday-2027", "Good Friday", date(2027, 3, 26), "public_holiday", ["all"], 5, "Long weekend: brunch and family meals"),
    ("labour-day-2027", "Labour Day", date(2027, 5, 1), "public_holiday", ["all"], 5, "Long weekend treat"),
    ("hari-raya-haji-2027", "Hari Raya Haji", date(2027, 5, 17), "public_holiday", ["malay", "halal"], 7, "Festive greetings and family meals"),
    ("vesak-2027", "Vesak Day", date(2027, 5, 20), "public_holiday", ["vegetarian", "chinese"], 7, "Vegetarian specials"),
    ("national-day-2027", "National Day", date(2027, 8, 9), "public_holiday", ["all"], 14, "Local favourites and NDP-watching gatherings"),
    ("deepavali-2027", "Deepavali", date(2027, 10, 28), "public_holiday", ["indian", "all"], 14, "Festive sweets, set menus and greetings"),
    ("christmas-2027", "Christmas Day", date(2027, 12, 25), "public_holiday", ["all"], 30, "Christmas set menus, group bookings, gift vouchers"),
    # Lunar-calendar festivals (not public holidays)
    ("ramadan-2026", "Ramadan begins (approx.)", date(2026, 2, 18), "festival", ["malay", "halal"], 10, "Buka puasa (iftar) sets and late-night hours"),
    ("dragon-boat-2026", "Dragon Boat Festival", date(2026, 6, 19), "festival", ["chinese"], 10, "Rice dumplings (bak chang)"),
    ("mid-autumn-2026", "Mid-Autumn Festival", date(2026, 9, 25), "festival", ["chinese", "all"], 21, "Mooncakes and family dinners"),
    ("ramadan-2027", "Ramadan begins (approx.)", date(2027, 2, 8), "festival", ["malay", "halal"], 10, "Buka puasa (iftar) sets and late-night hours"),
    ("dragon-boat-2027", "Dragon Boat Festival", date(2027, 6, 9), "festival", ["chinese"], 10, "Rice dumplings (bak chang)"),
    ("mid-autumn-2027", "Mid-Autumn Festival", date(2027, 9, 15), "festival", ["chinese", "all"], 21, "Mooncakes and family dinners"),
]


def _yearly(year: int) -> list:
    """Occasions on fixed or rule-based dates."""
    return [
        (f"valentines-{year}", "Valentine's Day", date(year, 2, 14), "occasion", ["all"], 14, "Dinner for two, set menus, bookings"),
        (f"mothers-day-{year}", "Mother's Day", _nth_weekday(year, 5, 6, 2), "occasion", ["all"], 14, "Family lunch, bookings, a treat for mums"),
        (f"fathers-day-{year}", "Father's Day", _nth_weekday(year, 6, 6, 3), "occasion", ["all"], 10, "Family meals and a treat for dads"),
        (f"halloween-{year}", "Halloween", date(year, 10, 31), "occasion", ["western", "cafe", "bar"], 7, "Themed drinks and desserts"),
        (f"singles-day-{year}", "11.11", date(year, 11, 11), "occasion", ["all"], 5, "One-day deal for followers"),
        (f"double-twelve-{year}", "12.12", date(year, 12, 12), "occasion", ["all"], 5, "One-day deal for followers"),
        (f"christmas-eve-{year}", "Christmas Eve", date(year, 12, 24), "occasion", ["all"], 30, "Christmas Eve dinner bookings"),
        (f"new-years-eve-{year}", "New Year's Eve", date(year, 12, 31), "occasion", ["all"], 21, "Countdown dinner and bookings"),
    ]


def occasions(start: date, end: date) -> list[dict]:
    """Every known occasion between start and end (inclusive), in date order."""
    rows = _FIXED + [r for y in range(start.year, end.year + 1) for r in _yearly(y)]
    out = [{"key": k, "name": n, "date": d, "kind": kind, "tags": tags, "lead_days": lead, "idea": idea}
           for k, n, d, kind, tags, lead, idea in rows if start <= d <= end]
    return sorted(out, key=lambda o: (o["date"], o["key"]))


def relevant(occasion: dict, cuisine_tags: Optional[list]) -> bool:
    """An occasion matters to everyone ("all") or to restaurants whose cuisine matches one of its tags."""
    tags = set(occasion["tags"])
    return "all" in tags or bool(tags & set(cuisine_tags or []))


def market_of(b: models.Business) -> dict:
    return MARKETS.get((b.settings or {}).get("market", DEFAULT_MARKET), MARKETS[DEFAULT_MARKET])


@router.get("/market")
async def get_market(user: models.User = Depends(require_role("owner", "manager", "staff"))):
    return market_of(user.business) | {"available": list(MARKETS)}
