"""
Push notifications through Firebase Cloud Messaging (HTTP v1). Android
phones get them from Firebase directly; iPhones through Apple, using the
APNs key uploaded in the Firebase console.

Switched on by FIREBASE_CREDENTIALS in .env: the path of the service
account JSON file downloaded from Firebase. Without it nothing is sent
and the apps keep checking in the background as before.

Sending happens after the database change is saved, on a short lived
thread, so a slow network never holds up a page.
"""
import base64
import json
import logging
import threading
import time

import requests
from django.conf import settings
from django.core.cache import cache
from django.db import transaction

log = logging.getLogger(__name__)

SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
TOKEN_URL = "https://oauth2.googleapis.com/token"
_creds_cache = {}


def _credentials():
    path = getattr(settings, "FIREBASE_CREDENTIALS", "")
    if not path:
        return None
    if path not in _creds_cache:
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            _creds_cache[path] = data if data.get("private_key") and data.get("client_email") and data.get("project_id") else None
        except (OSError, ValueError):
            log.exception("Could not read the Firebase service account file")
            _creds_cache[path] = None
    return _creds_cache[path]


def enabled():
    return _credentials() is not None


def _b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _access_token(creds):
    """A Google access token, kept for 50 minutes."""
    cached = cache.get("fcm:token")
    if cached:
        return cached
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    now = int(time.time())
    header = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    claims = _b64(json.dumps({"iss": creds["client_email"], "scope": SCOPE, "aud": TOKEN_URL, "iat": now, "exp": now + 3600}).encode())
    key = serialization.load_pem_private_key(creds["private_key"].encode(), password=None)
    signature = key.sign(f"{header}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256())
    assertion = f"{header}.{claims}.{_b64(signature)}"
    response = requests.post(TOKEN_URL, data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion}, timeout=15)
    response.raise_for_status()
    token = response.json()["access_token"]
    cache.set("fcm:token", token, 50 * 60)
    return token


def _send(tokens, title, body, data):
    creds = _credentials()
    if not creds or not tokens:
        return
    from .models import PushDevice

    try:
        access = _access_token(creds)
    except (requests.RequestException, KeyError, ValueError):
        log.exception("Could not get a Firebase access token")
        return
    url = f"https://fcm.googleapis.com/v1/projects/{creds['project_id']}/messages:send"
    payload_data = {k: str(v) for k, v in (data or {}).items()}
    dead = []
    for token in tokens:
        message = {
            "message": {
                "token": token,
                "notification": {"title": title[:120], "body": body[:240]},
                "data": payload_data,
                "android": {"priority": "high", "notification": {"channel_id": payload_data.get("channel", "activity"), "icon": "ic_stat_alumni",
                                                                 "color": "#6E1423", "tag": payload_data.get("tag", "")}},
                "apns": {"headers": {"apns-priority": "10"}, "payload": {"aps": {"sound": "default", "thread-id": payload_data.get("tag", "")}}},
            }
        }
        try:
            response = requests.post(url, json=message, headers={"Authorization": f"Bearer {access}"}, timeout=15)
        except requests.RequestException:
            log.warning("Firebase did not answer for one phone")
            continue
        gone = "UNREGISTERED" in response.text or ("INVALID_ARGUMENT" in response.text and "registration token" in response.text)
        if response.status_code in (400, 404) and gone:
            dead.append(token)
        elif response.status_code >= 400:
            log.warning("Firebase refused a push: %s %s", response.status_code, response.text[:200])
    if dead:
        PushDevice.objects.filter(token__in=dead).delete()


def push(users, title, body, data=None):
    """Sends one notification to every phone of the given members, after the current save completes."""
    if not enabled():
        return
    from .models import PushDevice

    ids = [u.pk for u in users if u is not None]
    if not ids:
        return

    def go():
        tokens = list(PushDevice.objects.filter(user_id__in=ids).values_list("token", flat=True))
        if tokens:
            threading.Thread(target=_send, args=(tokens, title, body, data), daemon=True).start()

    transaction.on_commit(go)


def push_note(note):
    """A bell note as a push notification, opening the same screen when tapped."""
    from api.serial import target

    push([note.user], "Alumni Connect", note.text, {"channel": "activity", "tag": f"note-{note.kind}", "target": json.dumps(target(note.link)), "id": note.pk})


def push_message(msg, readers):
    """A chat message to the people who should hear about it."""
    sender = msg.sender.get_full_name()
    conv = msg.conversation
    if conv.group_id:
        title = f"{sender} in {conv.group.name}"
        dest = {"screen": "group", "id": str(conv.group.public_id)}
    else:
        title = sender
        dest = {"screen": "chat", "id": str(msg.sender.public_id)}
    push(readers, title, msg.preview() or "Sent a message", {"channel": "messages", "tag": f"chat-{dest['id']}", "target": json.dumps(dest), "id": msg.pk})
