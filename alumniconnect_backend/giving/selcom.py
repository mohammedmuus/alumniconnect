"""
Selcom checkout: cards and mobile money on Selcom's own secure page.

We create an order and send the member to Selcom. When they come back, and
when Selcom calls our webhook, we ask Selcom for the order's status. Only
that answer from Selcom marks a payment as paid, never the browser.
"""
import base64
import hashlib
import hmac
import logging
from datetime import datetime

import requests
from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from . import keys

logger = logging.getLogger(__name__)


class SelcomError(Exception):
    pass


def is_configured():
    return all([keys.get("SELCOM_API_KEY"), keys.get("SELCOM_API_SECRET"), keys.get("SELCOM_VENDOR"), keys.get("SELCOM_BASE_URL")])


def test_mode():
    """Without keys on a development machine the built in test checkout stands in for Selcom."""
    return settings.DEBUG and not is_configured()


def available():
    return is_configured() or test_mode()


def _headers(fields):
    """Selcom signs each call: an HMAC SHA256 of the timestamp and the signed fields, keyed with the API secret."""
    stamp = datetime.now(timezone.get_current_timezone()).isoformat(timespec="seconds")
    names = list(fields.keys())
    message = "timestamp=" + stamp + "".join(f"&{k}={fields[k]}" for k in names)
    digest = base64.b64encode(hmac.new(keys.get("SELCOM_API_SECRET").encode(), message.encode(), hashlib.sha256).digest()).decode()
    return {
        "Content-Type": "application/json",
        "Authorization": "SELCOM " + base64.b64encode(keys.get("SELCOM_API_KEY").encode()).decode(),
        "Digest-Method": "HS256",
        "Digest": digest,
        "Timestamp": stamp,
        "Signed-Fields": ",".join(names),
    }


def _b64(text):
    return base64.b64encode(text.encode()).decode()


def create_order(payment, name, email, phone, remarks):
    """Creates the Selcom order and returns the secure page to send the member to."""
    site = settings.SITE_URL.rstrip("/")
    fields = {
        "vendor": keys.get("SELCOM_VENDOR"),
        "order_id": payment.external_id,
        "buyer_email": email or settings.DEFAULT_FROM_EMAIL.split("<")[-1].strip(">"),
        "buyer_name": (name or "Alumni member")[:60],
        "buyer_phone": phone or "",
        "amount": int(payment.amount),
        "currency": "TZS",
        "redirect_url": _b64(site + reverse("website:selcom_return", args=[payment.pk])),
        "cancel_url": _b64(site + reverse("website:selcom_return", args=[payment.pk])),
        "webhook": _b64(site + reverse("website:selcom_webhook", args=[keys.get("SELCOM_WEBHOOK_TOKEN")])),
        "buyer_remarks": remarks[:100],
        "merchant_remarks": payment.get_purpose_display(),
        "no_of_items": 1,
    }
    try:
        response = requests.post(f"{keys.get("SELCOM_BASE_URL")}/v1/checkout/create-order-minimal", json=fields, headers=_headers(fields), timeout=20)
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Selcom order failed: %s", exc)
        raise SelcomError("We could not reach the payment service. Please try again.") from exc
    rows = data.get("data") or []
    if str(data.get("resultcode")) != "000" or not rows:
        logger.warning("Selcom order refused: %s", data.get("message"))
        raise SelcomError("The payment service did not accept this payment. Please try again.")
    url = rows[0].get("payment_gateway_url", "")
    try:
        url = base64.b64decode(url).decode()
    except (ValueError, UnicodeDecodeError):
        pass
    if not url.startswith("https://"):
        raise SelcomError("The payment service did not accept this payment. Please try again.")
    return url


def order_status(payment):
    """Asks Selcom how the order stands. Returns (state, reference, amount): state is paid, failed or pending."""
    fields = {"order_id": payment.external_id}
    try:
        response = requests.get(f"{keys.get("SELCOM_BASE_URL")}/v1/checkout/order-status", params=fields, headers=_headers(fields), timeout=20)
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Selcom status check failed: %s", exc)
        return "pending", "", None
    rows = data.get("data") or []
    if not rows:
        return "pending", "", None
    row = rows[0]
    status = str(row.get("payment_status", "")).upper()
    state = "paid" if status == "COMPLETED" else "failed" if status in ("CANCELLED", "USERCANCELED", "REJECTED", "FAILED") else "pending"
    return state, str(row.get("transid") or row.get("reference") or ""), row.get("amount")


def check(payment):
    """Settles a pending Selcom payment from Selcom's own answer. Safe to call many times."""
    from .services import settle_payment

    if payment.status != "pending" or payment.gateway != "selcom" or test_mode():
        return payment
    state, reference, amount = order_status(payment)
    if state != "pending":
        settle_payment(payment.pk, state == "paid", provider_reference=reference, message="Selcom", amount=amount if state == "paid" else None)
        payment.refresh_from_db()
    return payment
