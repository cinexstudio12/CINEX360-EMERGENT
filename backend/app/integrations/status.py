"""Report which external systems this process can talk to.

Sprint 1 never calls them. A filled-in env var is reported as 'configured'
so it is obvious a key is present, and 'mode' stays 'stub' so it is obvious
the key is not used. Do not add a live HTTP call here.
"""

from __future__ import annotations


def _stub(configured: bool, detail: str) -> dict:
    return {"mode": "stub", "configured": configured, "detail": detail, "called": False}


def integration_status(settings) -> dict:
    return {
        "instagram": _stub(
            bool(settings.meta_app_id and settings.meta_app_secret),
            "Business Login for Instagram is Sprint 2. No Meta request is made.",
        ),
        "google_business_profile": _stub(
            bool(settings.google_client_id and settings.google_client_secret),
            "Google Business Profile connect is Sprint 2. No Google request is made.",
        ),
        "whatsapp": _stub(
            bool(settings.whatsapp_token and settings.whatsapp_phone_number_id),
            "WhatsApp Embedded Signup is Sprint 5. No message is sent.",
        ),
        "pos_live": _stub(
            bool(settings.pos_api_key),
            "The live POS connector is Sprint 6. CSV upload is the working path.",
        ),
        "llm": _stub(
            bool(settings.llm_api_key),
            "Menu parsing uses a local heuristic. Photos are not read. No model is called.",
        ),
        "email": {
            "mode": "log" if settings.email_provider == "log" else "stub",
            "configured": False,
            "detail": "Password reset is written to the local outbox. No email is sent.",
            "called": False,
        },
    }
