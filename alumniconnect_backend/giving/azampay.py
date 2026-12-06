"""
AzamPay mobile money checkout.

The customer approves the payment on their phone. AzamPay then calls our
callback URL, and only that callback marks a payment as paid.
"""
import logging

import requests
from django.conf import settings
from django.core.cache import cache

from . import keys

logger = logging.getLogger(__name__)

URLS = {
    True: {
        "token": "https://authenticator-sandbox.azampay.co.tz/AppRegistration/GenerateToken",
        "checkout": "https://sandbox.azampay.co.tz/azampay/mno/checkout",
    },
    False: {
        "token": "https://authenticator.azampay.co.tz/AppRegistration/GenerateToken",
        "checkout": "https://checkout.azampay.co.tz/azampay/mno/checkout",
    },
}
TOKEN_CACHE_KEY = "azampay:token"


class AzamPayError(Exception):
    pass


def is_configured():
    return all([keys.get("AZAMPAY_APP_NAME"), keys.get("AZAMPAY_CLIENT_ID"), keys.get("AZAMPAY_CLIENT_SECRET"), keys.get("AZAMPAY_API_KEY")])


def test_mode():
    """The built in test checkout works only on a development machine with no AzamPay keys."""
    return settings.DEBUG and not is_configured()


def payments_available():
    return is_configured() or test_mode()


def _urls():
    return URLS[keys.get("AZAMPAY_SANDBOX")]


def _token():
    token = cache.get(TOKEN_CACHE_KEY)
    if token:
        return token
    try:
        response = requests.post(
            _urls()["token"],
            json={
                "appName": keys.get("AZAMPAY_APP_NAME"),
                "clientId": keys.get("AZAMPAY_CLIENT_ID"),
                "clientSecret": keys.get("AZAMPAY_CLIENT_SECRET"),
            },
            timeout=20,
        )
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("AzamPay token request failed: %s", exc)
        raise AzamPayError("We could not reach the payment service. Please try again.") from exc
    token = (data.get("data") or {}).get("accessToken")
    if not token:
        logger.warning("AzamPay token refused: %s", data.get("message"))
        raise AzamPayError("The payment service is not available right now.")
    cache.set(TOKEN_CACHE_KEY, token, 50 * 60)
    return token


def mno_checkout(payment):
    """Sends the payment request to the customer's phone. Returns the AzamPay transaction id."""
    try:
        response = requests.post(
            _urls()["checkout"],
            json={
                "accountNumber": payment.phone,
                "amount": str(payment.amount),
                "currency": "TZS",
                "externalId": payment.external_id,
                "provider": payment.provider,
            },
            headers={"Authorization": f"Bearer {_token()}", "X-API-Key": keys.get("AZAMPAY_API_KEY")},
            timeout=30,
        )
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("AzamPay checkout failed: %s", exc)
        raise AzamPayError("We could not reach the payment service. Please try again.") from exc
    if response.status_code == 401:
        cache.delete(TOKEN_CACHE_KEY)
    if not data.get("success"):
        logger.warning("AzamPay checkout refused: %s", data.get("message"))
        raise AzamPayError("The payment could not be started. Check the phone number and network, then try again.")
    return str(data.get("transactionId") or "")


def normalise_phone(value):
    """Returns 2557XXXXXXXX or an empty string."""
    digits = "".join(ch for ch in str(value) if ch.isdigit())
    if digits.startswith("0") and len(digits) == 10:
        digits = "255" + digits[1:]
    elif len(digits) == 9:
        digits = "255" + digits
    return digits if len(digits) == 12 and digits.startswith("255") else ""
