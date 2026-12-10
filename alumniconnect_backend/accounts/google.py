"""
Sign in with Google for members who already have an account. Google's ID
token is checked here: its signature against Google's published keys, who
it was made for, who issued it, that it has not expired and that Google has
verified the email. Only then is the email matched to a member.
"""
import base64
import hashlib
import json
import secrets
import time
from urllib.parse import urlencode

import requests
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from django.conf import settings
from django.core.cache import cache

CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
MAX_TOKEN = 4096
LEEWAY = 60


class GoogleError(Exception):
    pass


def enabled():
    return bool(settings.GOOGLE_CLIENT_ID)


def web_enabled():
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def audiences():
    return {a for a in [settings.GOOGLE_CLIENT_ID, *settings.GOOGLE_APP_CLIENT_IDS] if a}


def _b64(part):
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def _keys(refresh=False):
    keys = None if refresh else cache.get("google-certs")
    if keys is None:
        try:
            response = requests.get(CERTS_URL, timeout=8)
            response.raise_for_status()
            keys = {k["kid"]: k for k in response.json().get("keys", []) if k.get("kty") == "RSA" and k.get("kid")}
        except (requests.RequestException, ValueError, KeyError) as exc:
            raise GoogleError("Google could not be reached. Please try again.") from exc
        cache.set("google-certs", keys, 3600)
    return keys


def _public_key(jwk):
    n = int.from_bytes(_b64(jwk["n"]), "big")
    e = int.from_bytes(_b64(jwk["e"]), "big")
    return rsa.RSAPublicNumbers(e, n).public_key()


def verify_id_token(token, allowed=None):
    """The checked claims of a Google ID token. Raises GoogleError for anything that is not right."""
    allowed = allowed or audiences()
    if not allowed:
        raise GoogleError("Sign in with Google is not set up.")
    if not isinstance(token, str) or len(token) > MAX_TOKEN or token.count(".") != 2:
        raise GoogleError("That Google sign in is not valid.")
    head_b64, body_b64, sig_b64 = token.split(".")
    try:
        header, claims, signature = json.loads(_b64(head_b64)), json.loads(_b64(body_b64)), _b64(sig_b64)
    except (ValueError, TypeError) as exc:
        raise GoogleError("That Google sign in is not valid.") from exc
    if not isinstance(header, dict) or not isinstance(claims, dict) or header.get("alg") != "RS256" or not header.get("kid"):
        raise GoogleError("That Google sign in is not valid.")
    keys = _keys()
    jwk = keys.get(header["kid"]) or _keys(refresh=True).get(header["kid"])
    if jwk is None:
        raise GoogleError("That Google sign in is not valid.")
    try:
        _public_key(jwk).verify(signature, f"{head_b64}.{body_b64}".encode(), padding.PKCS1v15(), hashes.SHA256())
    except Exception as exc:
        raise GoogleError("That Google sign in is not valid.") from exc
    now = time.time()
    aud = claims.get("aud")
    aud_ok = aud in allowed if isinstance(aud, str) else isinstance(aud, list) and any(a in allowed for a in aud)
    if (claims.get("iss") not in ISSUERS or not aud_ok or not isinstance(claims.get("exp"), (int, float)) or claims["exp"] + LEEWAY < now
            or not isinstance(claims.get("iat"), (int, float)) or claims["iat"] - LEEWAY > now):
        raise GoogleError("That Google sign in has expired or was not made for Alumni Connect.")
    if claims.get("email_verified") not in (True, "true") or not claims.get("email"):
        raise GoogleError("Google has not verified the email on that account.")
    return claims


def member_for(claims):
    """The active member whose email matches the Google account, or None."""
    from accounts.models import User

    user = User.objects.filter(email__iexact=str(claims["email"]).strip()).select_related("profile").first()
    if user is None or not user.is_active or user.is_staff or getattr(user, "profile", None) is None or not user.profile.member_id:
        return None
    return user


# ─────────────────────────────────────────────────────────────
# WEB: the usual OAuth redirect with state and PKCE
# ─────────────────────────────────────────────────────────────
def start_url(request, redirect_uri):
    state, verifier, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(48), secrets.token_urlsafe(24)
    request.session["google_oauth"] = {"state": state, "verifier": verifier, "nonce": nonce, "at": time.time()}
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    query = {"client_id": settings.GOOGLE_CLIENT_ID, "redirect_uri": redirect_uri, "response_type": "code", "scope": "openid email profile",
             "state": state, "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256", "prompt": "select_account"}
    return f"{AUTH_URL}?{urlencode(query)}"


def finish(request, redirect_uri):
    """Checks the state Google sent back, swaps the code for an ID token and checks the token."""
    saved = request.session.pop("google_oauth", None)
    state, code = request.GET.get("state", ""), request.GET.get("code", "")
    if not saved or not code or not secrets.compare_digest(str(saved.get("state", "")), state) or time.time() - saved.get("at", 0) > 600:
        raise GoogleError("That Google sign in expired. Please try again.")
    try:
        response = requests.post(TOKEN_URL, timeout=10, data={
            "code": code[:512], "client_id": settings.GOOGLE_CLIENT_ID, "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": redirect_uri, "grant_type": "authorization_code", "code_verifier": saved["verifier"]})
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise GoogleError("Google could not be reached. Please try again.") from exc
    if response.status_code != 200 or "id_token" not in data:
        raise GoogleError("Google did not confirm the sign in. Please try again.")
    claims = verify_id_token(data["id_token"], {settings.GOOGLE_CLIENT_ID})
    if not secrets.compare_digest(str(claims.get("nonce", "")), saved["nonce"]):
        raise GoogleError("That Google sign in is not valid.")
    return claims
