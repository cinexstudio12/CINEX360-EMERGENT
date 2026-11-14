"""AI images: enhancing a photo and generating a picture from a prompt (F20).

Provider chosen with IMAGE_PROVIDER: "openai" (default when OPENAI_API_KEY is set) or "none".
Model: IMAGE_MODEL (default gpt-image-1). Claude can't make images, so this is a separate provider.

Enhancing must never change the food: the instruction below keeps the dish, portion and garnish
exactly as photographed and only improves light, colour, sharpness and background."""
import base64
import logging
import os

import httpx

logger = logging.getLogger(__name__)
OPENAI = "https://api.openai.com/v1"

ENHANCE_INSTRUCTION = (
    "Retouch this exact photograph like a professional food photographer. Keep the food exactly as it is: the same dish, "
    "portion size, ingredients, toppings, plating and garnish. Do not add, remove, enlarge or change any food. Only improve "
    "lighting, exposure, white balance, colour, sharpness, and tidy distracting background clutter. Keep it realistic."
)
SIZES = {"square": "1024x1024", "portrait": "1024x1536", "landscape": "1536x1024"}


class ImageAIError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.message, self.status = message, status


def provider() -> str:
    return os.environ.get("IMAGE_PROVIDER") or ("openai" if os.environ.get("OPENAI_API_KEY") else "none")


def available() -> bool:
    return provider() == "openai" and bool(os.environ.get("OPENAI_API_KEY"))


def _model() -> str:
    return os.environ.get("IMAGE_MODEL", "gpt-image-1")


def _headers() -> dict:
    return {"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"}


def _image_from(r: httpx.Response) -> bytes:
    if r.status_code == 401:
        raise ImageAIError("The image service rejected the API key", 503)
    if r.status_code == 400:
        raise ImageAIError("The image service couldn't make this picture (it may break its content rules). Try different wording.", 422)
    if r.status_code == 429:
        raise ImageAIError("The image service is busy. Try again in a minute.", 429)
    if r.status_code >= 400:
        raise ImageAIError(f"The image service returned an error ({r.status_code})")
    try:
        return base64.b64decode(r.json()["data"][0]["b64_json"])
    except (KeyError, IndexError, ValueError):
        raise ImageAIError("The image service returned no picture")


def _check():
    if not available():
        raise ImageAIError("AI images aren't set up yet: the server has no image service key.", 503)


async def generate(prompt: str, aspect: str = "square") -> bytes:
    _check()
    try:
        async with httpx.AsyncClient(timeout=180) as client:
            r = await client.post(f"{OPENAI}/images/generations", headers=_headers(),
                                  json={"model": _model(), "prompt": prompt, "size": SIZES.get(aspect, SIZES["square"]), "n": 1})
    except httpx.HTTPError as e:
        raise ImageAIError(f"Couldn't reach the image service ({e.__class__.__name__})")
    return _image_from(r)


async def enhance(image_png: bytes, aspect: str = "square") -> bytes:
    _check()
    try:
        async with httpx.AsyncClient(timeout=180) as client:
            r = await client.post(f"{OPENAI}/images/edits", headers=_headers(),
                                  data={"model": _model(), "prompt": ENHANCE_INSTRUCTION, "size": SIZES.get(aspect, SIZES["square"])},
                                  files={"image": ("photo.png", image_png, "image/png")})
    except httpx.HTTPError as e:
        raise ImageAIError(f"Couldn't reach the image service ({e.__class__.__name__})")
    return _image_from(r)
