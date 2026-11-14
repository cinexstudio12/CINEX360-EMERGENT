"""Writing with Claude: post captions, review replies and image prompts.

When no Anthropic API key is set (or the call fails), simple templates are used instead, so every feature
still works; results say which was used ("ai" or "template"). Prompts carry the guardrails: no invented
facts or prices, no health claims, never offer anything in exchange for a review."""
import json
import logging
import os
from typing import Optional

import anthropic

logger = logging.getLogger(__name__)
MODEL = os.environ.get("AI_TEXT_MODEL", "claude-sonnet-5-5")

RULES = (
    "Rules: write for a small restaurant in Singapore, in natural Singapore English. Only mention dishes, prices, "
    "offers and facts given to you; never invent them. No health or medical claims. No claims like 'best in "
    "Singapore'. Never offer discounts, freebies or anything else in exchange for a review. Keep emojis to two at most."
)

_client: Optional[anthropic.AsyncAnthropic] = None


def available() -> bool:
    if os.environ.get("AI_TEXT", "on").lower() == "off":
        return False
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def _get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic()
    return _client


def describe_business(name: str, profile: dict) -> str:
    p = profile or {}
    parts = [f"Restaurant: {name}."]
    if p.get("cuisine_tags"):
        parts.append("Cuisine: " + ", ".join(p["cuisine_tags"]) + ".")
    if p.get("concept"):
        parts.append(f"Type: {p['concept'].replace('_', ' ')}.")
    if p.get("description"):
        parts.append(f"About: {p['description']}")
    if p.get("signature_dishes"):
        parts.append("Signature dishes: " + ", ".join(p["signature_dishes"]) + ".")
    if p.get("audience"):
        parts.append("Customers: " + ", ".join(a.replace("_", " ") for a in p["audience"]) + ".")
    if p.get("brand_voice"):
        parts.append(f"Voice: {p['brand_voice']}.")
    return " ".join(parts)


async def _structured(system: str, prompt: str, schema: dict, max_tokens: int = 2000) -> Optional[dict]:
    """Ask Claude for JSON matching `schema`. Returns None when unavailable or on any failure."""
    if not available():
        return None
    try:
        response = await _get_client().beta.messages.create(
            model=MODEL, max_tokens=max_tokens, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            system=system, messages=[{"role": "user", "content": prompt}],
        )
        if response.stop_reason in ("refusal", "max_tokens"):
            return None
        text = next((b.text for b in response.content if b.type == "text"), "")
        return json.loads(text)
    except (anthropic.AnthropicError, TypeError, json.JSONDecodeError, ValueError) as e:
        if isinstance(e, TypeError) and "authentication method" not in str(e):
            raise
        logger.warning("AI text unavailable, using templates: %s", e)
        return None


# --- Post captions ---------------------------------------------------------------------------

CAPTIONS_SCHEMA = {
    "type": "object",
    "properties": {"drafts": {"type": "array", "items": {"type": "object", "properties": {
        "caption": {"type": "string"}, "hashtags": {"type": "array", "items": {"type": "string"}},
        "photo_idea": {"type": "string"}}, "required": ["caption", "hashtags", "photo_idea"], "additionalProperties": False}}},
    "required": ["drafts"], "additionalProperties": False,
}


def _tag(s: str) -> str:
    return "".join(ch for ch in s.title() if ch.isalnum())


def template_captions(name: str, profile: dict, occasion: Optional[dict], idea: Optional[str], count: int) -> list[dict]:
    dishes = (profile or {}).get("signature_dishes") or ["our favourites"]
    base_tags = ["SGFood", "SingaporeEats", _tag(name)]
    out = []
    for i in range(count):
        dish = dishes[i % len(dishes)]
        if occasion:
            caption = [f"{occasion['name']} is coming! Celebrate with {dish} at {name}.",
                       f"Plan your {occasion['name']} meal with us. {dish} is waiting for you at {name}.",
                       f"Wishing everyone a happy {occasion['name']}! Drop by {name} for {dish}."][i % 3]
            tags = base_tags + [_tag(occasion["name"])]
        elif idea:
            caption = [f"{idea.strip().rstrip('.')}. See you at {name}!", f"New at {name}: {idea.strip().rstrip('.')}.",
                       f"{idea.strip().rstrip('.')}. Come try it at {name}."][i % 3]
            tags = base_tags
        else:
            caption = [f"Craving {dish}? We've got you. See you at {name}.", f"{dish}, made fresh every day at {name}.",
                       f"Your weekday treat: {dish} at {name}."][i % 3]
            tags = base_tags + [_tag(dish)]
        out.append({"caption": caption, "hashtags": tags[:6], "photo_idea": f"A close-up photo of {dish}"})
    return out


async def captions(name: str, profile: dict, occasion: Optional[dict], idea: Optional[str], count: int = 3) -> tuple[list[dict], str]:
    """Instagram caption drafts. Returns (drafts, "ai" | "template")."""
    about = describe_business(name, profile)
    topic = f"Occasion: {occasion['name']} on {occasion['date']:%d %b %Y}. Angle: {occasion['idea']}." if occasion else ""
    if idea:
        topic += f" Owner's idea: {idea}"
    prompt = (f"{about}\n{topic or 'Everyday post about the restaurant.'}\n\nWrite {count} different Instagram captions "
              f"(each under 60 words, different angles), 3-6 relevant hashtags each without '#', and for each a one-line "
              f"idea for the photo to use.")
    data = await _structured(f"You write Instagram captions for restaurants. {RULES}", prompt, CAPTIONS_SCHEMA)
    drafts = (data or {}).get("drafts") or []
    if drafts:
        return [{"caption": d["caption"].strip(), "hashtags": [h.lstrip("#") for h in d["hashtags"]][:8],
                 "photo_idea": d["photo_idea"]} for d in drafts[:count]], "ai"
    return template_captions(name, profile, occasion, idea, count), "template"


# --- Review replies ----------------------------------------------------------------------------

REPLY_SCHEMA = {"type": "object", "properties": {"reply": {"type": "string"}}, "required": ["reply"], "additionalProperties": False}


def template_reply(name: str, rating: int, author: Optional[str]) -> str:
    who = (author or "").split(" ")[0] or "there"
    if rating >= 4:
        return f"Hi {who}, thank you so much for the kind words! We're so glad you enjoyed your visit to {name}. See you again soon!"
    if rating == 3:
        return (f"Hi {who}, thank you for your feedback. We'd love to do better next time; if you're happy to share more, "
                f"please message us. Hope to see you again at {name}.")
    return (f"Hi {who}, we're sorry your visit didn't meet expectations, and thank you for telling us. We'd like to make it "
            f"right; please message us so we can look into it. - The {name} team")


async def review_reply(name: str, profile: dict, rating: int, author: Optional[str], text: Optional[str]) -> tuple[str, str]:
    """A reply to a public review. Returns (reply, "ai" | "template")."""
    prompt = (f"{describe_business(name, profile)}\n\nA customer left a {rating}-star review"
              f"{' by ' + author if author else ''}:\n\"{text or '(no text)'}\"\n\nWrite a short public reply from the "
              f"restaurant (under 70 words). Thank them; for a low rating, apologise without arguing, don't admit legal "
              f"liability, and invite them to message the restaurant. Don't mention any personal details.")
    data = await _structured(f"You reply to restaurant reviews on Google. {RULES}", prompt, REPLY_SCHEMA, 800)
    if data and data.get("reply", "").strip():
        return data["reply"].strip(), "ai"
    return template_reply(name, rating, author), "template"


# --- Image prompts --------------------------------------------------------------------------------

PROMPT_SCHEMA = {"type": "object", "properties": {"prompt": {"type": "string"}}, "required": ["prompt"], "additionalProperties": False}
STYLES = {
    "photo": "realistic food photography, natural light, shallow depth of field",
    "flatlay": "top-down flat lay food photography on a clean table",
    "festive": "festive, celebratory food photography with tasteful seasonal decorations",
    "poster": "clean promotional graphic with plenty of empty space for text, no words in the image",
}


def template_image_prompt(description: str, style: str) -> str:
    return f"{description.strip().rstrip('.')}. Style: {STYLES.get(style, STYLES['photo'])}. Appetising, high quality, no text, no logos."


async def image_prompt(name: str, profile: dict, description: str, style: str) -> tuple[str, str]:
    prompt = (f"{describe_business(name, profile)}\n\nThe owner wants an image: \"{description}\". Style: "
              f"{STYLES.get(style, STYLES['photo'])}.\nWrite one detailed prompt for an image model (under 90 words): subject, "
              f"setting, lighting, composition. No text, logos or real people's faces in the image.")
    data = await _structured("You write prompts for image generation models. Describe only what the owner asked for.", prompt,
                             PROMPT_SCHEMA, 600)
    if data and data.get("prompt", "").strip():
        return data["prompt"].strip(), "ai"
    return template_image_prompt(description, style), "template"
