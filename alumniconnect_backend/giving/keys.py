"""
Payment gateway settings, read from Management first and from .env when
Management is set to use the server file.
"""
from django.conf import settings

SELCOM_LIVE_URL = "https://apigw.selcommobile.com"


def _keys():
    from siteconfig.models import PaymentKeys

    return PaymentKeys.load()


def get(name):
    k = _keys()
    if name.startswith("AZAMPAY_") and k.azampay_mode:
        return {
            "AZAMPAY_SANDBOX": k.azampay_mode == "sandbox",
            "AZAMPAY_APP_NAME": k.azampay_app_name,
            "AZAMPAY_CLIENT_ID": k.azampay_client_id,
            "AZAMPAY_CLIENT_SECRET": k.reveal("azampay_client_secret"),
            "AZAMPAY_API_KEY": k.reveal("azampay_api_key"),
            "AZAMPAY_CALLBACK_TOKEN": k.reveal("azampay_callback_token"),
        }[name]
    if name.startswith("SELCOM_") and k.selcom_mode:
        live = k.selcom_mode == "live"
        return {
            "SELCOM_BASE_URL": SELCOM_LIVE_URL,
            "SELCOM_VENDOR": k.selcom_vendor if live else "",
            "SELCOM_API_KEY": k.reveal("selcom_api_key") if live else "",
            "SELCOM_API_SECRET": k.reveal("selcom_api_secret") if live else "",
            "SELCOM_WEBHOOK_TOKEN": k.reveal("selcom_webhook_token") if live else "",
        }[name]
    return getattr(settings, name)
