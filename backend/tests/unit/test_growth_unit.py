"""Unit tests: market calendar, guardrails, Growth Score maths, AI fallbacks, photo processing, image service."""
import base64
import io
from datetime import date
from types import SimpleNamespace

import pytest
from PIL import Image

import ai_text
import autonomy
import growth
import image_ai
import market
import media
import onboarding


# --- Market calendar --------------------------------------------------------------------

def test_mom_holidays_and_rule_based_dates():
    o = {x["key"]: x for x in market.occasions(date(2026, 1, 1), date(2027, 12, 31))}
    assert o["deepavali-2026"]["date"] == date(2026, 11, 8) and o["deepavali-2026"]["kind"] == "public_holiday"
    assert o["cny-2027"]["date"] == date(2027, 2, 6) and o["hari-raya-puasa-2027"]["date"] == date(2027, 3, 10)
    assert o["mothers-day-2026"]["date"] == date(2026, 5, 10)   # 2nd Sunday of May
    assert o["fathers-day-2027"]["date"] == date(2027, 6, 20)   # 3rd Sunday of June
    assert o["christmas-eve-2026"]["date"] == date(2026, 12, 24)
    dates = [x["date"] for x in market.occasions(date(2026, 1, 1), date(2027, 12, 31))]
    assert dates == sorted(dates)


def test_occasions_window_and_relevance():
    nov = market.occasions(date(2026, 11, 1), date(2026, 11, 30))
    assert [x["key"] for x in nov] == ["deepavali-2026", "singles-day-2026"]
    deepavali = nov[0]
    assert market.relevant(deepavali, ["chinese"]) is True   # tagged "all" too
    raya = next(x for x in market.occasions(date(2026, 3, 1), date(2026, 3, 31)) if x["key"] == "hari-raya-puasa-2026")
    assert market.relevant(raya, ["malay"]) and not market.relevant(raya, ["japanese"]) and not market.relevant(raya, None)


# --- Guardrails and modes ---------------------------------------------------------------------

def biz(**settings):
    return SimpleNamespace(settings=settings, name="Kopi Corner")


def test_offer_guardrails():
    b = biz()
    assert autonomy.offer_problems(b, {"discount_type": "percent", "discount_value": 15}) == []
    assert autonomy.offer_problems(b, {"discount_type": "percent", "discount_value": 25}) == ["25% off is above your limit of 20%"]
    assert autonomy.offer_problems(b, {"discount_type": "amount", "discount_value": 12}) == ["S$12 off is above your limit of S$10"]
    assert autonomy.offer_problems(b, {"discount_type": "item"}) == [] and autonomy.offer_problems(b, None) == []
    strict = biz(autonomy={"max_discount_pct": 10})
    assert autonomy.offer_problems(strict, {"discount_type": "percent", "discount_value": 15})


def test_copilot_only_runs_switched_on_actions():
    assert autonomy.can_auto(biz(), "winback") is False  # advisor by default
    co = biz(autonomy={"mode": "copilot", "auto": {"winback": True}})
    assert autonomy.can_auto(co, "winback") and not autonomy.can_auto(co, "festival_posts")
    assert not autonomy.can_auto(biz(autonomy={"mode": "advisor", "auto": {"winback": True}}), "winback")


# --- Growth Score -------------------------------------------------------------------------------

def test_score_is_weighted_over_parts_with_data():
    parts = [growth.part("capture", 80, []), growth.part("repeat", 40, []), growth.part("sales", None, []),
             growth.part("reputation", None, [], status="not_connected")]
    r = growth.combine(parts)
    assert r["score"] == 60 and r["confidence"] == 0.4  # (80*20 + 40*20) / 40
    assert parts[2]["status"] == "low_data" and parts[3]["status"] == "not_connected"


def test_no_score_below_minimum_confidence():
    r = growth.combine([growth.part("marketing", 90, []), growth.part("capture", None, [])])
    assert r["score"] is None and r["confidence"] == 0.1


def test_part_scores_are_clamped():
    assert growth.part("sales", 140, [])["score"] == 100 and growth.part("sales", -5, [])["score"] == 0


# --- Onboarding --------------------------------------------------------------------------------

def test_profile_missing_answers_and_cleaning():
    assert onboarding.missing({}) == ["cuisine", "signature dishes", "who your customers are", "your goals", "how you sound"]
    p = onboarding.ProfileIn(signature_dishes=["  Laksa ", "", "Kaya toast"], instagram_handle="@kopicorner")
    assert p.signature_dishes == ["Laksa", "Kaya toast"] and p.instagram_handle == "kopicorner"
    with pytest.raises(ValueError):
        onboarding.ProfileIn(goals=["more_regulars", "new_customers", "more_reviews", "grow_instagram"])  # max 3


# --- AI text fallbacks -------------------------------------------------------------------------

@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_templates_when_ai_is_off(monkeypatch):
    monkeypatch.setenv("AI_TEXT", "off")
    occasion = {"name": "Deepavali", "date": date(2026, 11, 8), "idea": "Festive sweets"}
    drafts, source = await ai_text.captions("Kopi Corner", {"signature_dishes": ["Laksa"]}, occasion, None, 3)
    assert source == "template" and len(drafts) == 3 and len({d["caption"] for d in drafts}) == 3
    assert all("Deepavali" in d["caption"] and "Deepavali" in d["hashtags"] for d in drafts)
    reply, source = await ai_text.review_reply("Kopi Corner", {}, 2, "Mei Ling", "Cold food")
    assert source == "template" and reply.startswith("Hi Mei, we're sorry")
    assert "free" not in reply.lower() and "discount" not in reply.lower()  # never trade anything for reviews
    prompt, _ = await ai_text.image_prompt("Kopi Corner", {}, "bowl of laksa with prawns.", "flatlay")
    assert prompt.startswith("bowl of laksa with prawns. Style: top-down flat lay") and "no text" in prompt


@pytest.mark.anyio
async def test_claude_output_is_used_when_available(monkeypatch):
    async def fake(system, prompt, schema, max_tokens=2000):
        assert "Never offer discounts" in system and "Laksa" in prompt
        return {"drafts": [{"caption": " Hot laksa today ", "hashtags": ["#SGFood", "Laksa"], "photo_idea": "Steam rising"}]}
    monkeypatch.setattr(ai_text, "_structured", fake)
    drafts, source = await ai_text.captions("Kopi Corner", {"signature_dishes": ["Laksa"]}, None, None, 1)
    assert source == "ai" and drafts == [{"caption": "Hot laksa today", "hashtags": ["SGFood", "Laksa"], "photo_idea": "Steam rising"}]


# --- Photos ---------------------------------------------------------------------------------------

def jpeg_with_gps(size=(3000, 2000)) -> bytes:
    img = Image.new("RGB", size, (180, 90, 40))
    exif = Image.Exif()
    exif[0x0112] = 6  # orientation: rotated 90 degrees
    exif[0x8825] = {2: (1.0, 17.0, 0.0), 4: (103.0, 51.0, 0.0)}  # GPS
    out = io.BytesIO()
    img.save(out, format="JPEG", exif=exif)
    return out.getvalue()


def test_uploads_are_upright_resized_and_lose_location():
    data, w, h = media.to_jpeg(jpeg_with_gps())
    assert (w, h) == (1365, 2048)  # rotated upright, longest edge 2048
    img = Image.open(io.BytesIO(data))
    assert not img.getexif().get(0x8825) and not img.info.get("exif")
    with pytest.raises(Exception):
        media.to_jpeg(b"not an image")


def test_quick_fix_crops_for_instagram():
    src, _, _ = media.to_jpeg(jpeg_with_gps((2000, 1500)))
    for aspect, size in (("square", (1080, 1080)), ("portrait", (1080, 1350)), ("landscape", (1080, 565))):
        assert Image.open(io.BytesIO(media.quick_fix(src, aspect))).size == size
    assert Image.open(io.BytesIO(media.quick_fix(src, None))).size == (1500, 2000)  # straightened, not cropped


# --- Image service (HTTP faked) ---------------------------------------------------------------------

class FakeHttp:
    def __init__(self, status=200, body=None):
        self.status, self.body, self.calls = status, body, []

    def __call__(self, *a, **kw):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, **kw):
        self.calls.append({"url": url, **kw})
        return SimpleNamespace(status_code=self.status, json=lambda: self.body)


@pytest.mark.anyio
async def test_image_service_requests_and_errors(monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    png = base64.b64encode(b"fake-image").decode()
    http = FakeHttp(body={"data": [{"b64_json": png}]})
    monkeypatch.setattr(image_ai.httpx, "AsyncClient", http)
    assert await image_ai.generate("laksa", "portrait") == b"fake-image"
    assert http.calls[0]["url"].endswith("/images/generations") and http.calls[0]["json"]["size"] == "1024x1536"
    assert http.calls[0]["headers"]["Authorization"] == "Bearer sk-test"
    await image_ai.enhance(b"png-bytes")
    assert http.calls[1]["url"].endswith("/images/edits") and "exactly as it is" in http.calls[1]["data"]["prompt"]
    for status, msg in ((400, "content rules"), (401, "rejected the API key"), (429, "busy"), (500, "returned an error")):
        monkeypatch.setattr(image_ai.httpx, "AsyncClient", FakeHttp(status=status, body={}))
        with pytest.raises(image_ai.ImageAIError, match=msg):
            await image_ai.generate("x")
    monkeypatch.setenv("IMAGE_PROVIDER", "none")
    with pytest.raises(image_ai.ImageAIError, match="aren't set up"):
        await image_ai.generate("x")
