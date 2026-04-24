"""Fire-and-forget webhook notifications on pipeline completion."""

import hashlib
import hmac
import json
import time

import requests

from app.config import settings


def emit(event: str, payload: dict) -> bool:
    """
    POST a JSON event to WEBHOOK_URL if configured.
    Signs the body with HMAC-SHA256 using WEBHOOK_SECRET.
    Returns True if delivered (2xx), False otherwise.
    """
    url = settings.WEBHOOK_URL
    if not url:
        return False

    body = json.dumps({"event": event, "timestamp": time.time(), **payload})
    secret = settings.WEBHOOK_SECRET.encode() if settings.WEBHOOK_SECRET else b"unsigned"
    sig = hmac.new(secret, body.encode(), hashlib.sha256).hexdigest()

    try:
        r = requests.post(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "X-Pipeline-Signature": f"sha256={sig}",
            },
            timeout=10,
        )
        return r.status_code < 300
    except Exception as e:
        print(f"[WEBHOOK] Delivery failed: {e}")
        return False
