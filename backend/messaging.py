"""Send WhatsApp, SMS and email to customers, and record every message.

Providers are chosen with environment variables:
  WHATSAPP_PROVIDER = log (default) | meta    META_WA_TOKEN, META_WA_PHONE_NUMBER_ID
  SMS_PROVIDER      = log (default) | twilio  TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM
Email always goes through emailer (Mailpit locally).

With the "log" provider nothing leaves the server: the message is stored in outbound_messages
with status "logged" and shown in the workspace's message log. That's how WhatsApp and SMS
work locally until real accounts are connected.
"""
import logging
import os
import uuid
from decimal import Decimal
from typing import Optional

import httpx

import emailer
import models

logger = logging.getLogger(__name__)

WHATSAPP_PROVIDER = os.environ.get("WHATSAPP_PROVIDER", "log")
SMS_PROVIDER = os.environ.get("SMS_PROVIDER", "log")
GRAPH_API = "https://graph.facebook.com/v20.0"

# Estimated cost per message in SGD, used for campaign return. Adjust to your actual rates.
COSTS = {
    "whatsapp": Decimal(os.environ.get("MESSAGE_COST_WHATSAPP", "0.11")),
    "sms": Decimal(os.environ.get("MESSAGE_COST_SMS", "0.05")),
    "email": Decimal(os.environ.get("MESSAGE_COST_EMAIL", "0")),
}


class SendError(Exception):
    pass


async def _whatsapp(to: str, body: str, template: Optional[str]) -> Optional[str]:
    if WHATSAPP_PROVIDER != "meta":
        return None
    phone_id = os.environ["META_WA_PHONE_NUMBER_ID"]
    payload = {"messaging_product": "whatsapp", "to": to.lstrip("+")}
    if template:
        # Starting a conversation needs a pre-approved template; the body goes in as its one parameter
        payload |= {"type": "template", "template": {"name": template, "language": {"code": "en"},
                    "components": [{"type": "body", "parameters": [{"type": "text", "text": body}]}]}}
    else:
        payload |= {"type": "text", "text": {"body": body}}
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(f"{GRAPH_API}/{phone_id}/messages", json=payload,
                              headers={"Authorization": f"Bearer {os.environ['META_WA_TOKEN']}"})
    if r.status_code >= 400:
        raise SendError(f"WhatsApp API {r.status_code}: {r.text[:300]}")
    return (r.json().get("messages") or [{}])[0].get("id")


async def _sms(to: str, body: str) -> Optional[str]:
    if SMS_PROVIDER != "twilio":
        return None
    sid = os.environ["TWILIO_ACCOUNT_SID"]
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                              data={"To": to, "From": os.environ["TWILIO_FROM"], "Body": body},
                              auth=(sid, os.environ["TWILIO_AUTH_TOKEN"]))
    if r.status_code >= 400:
        raise SendError(f"SMS API {r.status_code}: {r.text[:300]}")
    return r.json().get("sid")


def provider_for(channel: str) -> str:
    return {"whatsapp": WHATSAPP_PROVIDER, "sms": SMS_PROVIDER, "email": "smtp"}[channel]


async def send(session, business_id: uuid.UUID, channel: str, to: str, body: str, *, subject: Optional[str] = None,
               customer_id=None, campaign_id=None, voucher_id=None, whatsapp_template: Optional[str] = None) -> models.OutboundMessage:
    """Send (or log) one message and record it. Failures are recorded, not raised. Caller commits."""
    provider = provider_for(channel)
    status, provider_id, error = "sent", None, None
    try:
        if channel == "email":
            await emailer.send(to, subject or "A message for you", body)
        elif channel == "whatsapp":
            provider_id = await _whatsapp(to, body, whatsapp_template)
        else:
            provider_id = await _sms(to, body)
        if provider == "log":
            status = "logged"
    except (SendError, httpx.HTTPError, KeyError) as e:
        status, error = "failed", str(e)[:500]
        logger.error("Sending %s to %s failed: %s", channel, to, e)
    msg = models.OutboundMessage(
        id=uuid.uuid4(), business_id=business_id, customer_id=customer_id, campaign_id=campaign_id,
        voucher_id=voucher_id, channel=channel, to=to, body=body, status=status, provider=provider,
        provider_message_id=provider_id, error=error, cost=COSTS[channel] if status != "failed" else Decimal("0"),
    )
    session.add(msg)
    return msg
