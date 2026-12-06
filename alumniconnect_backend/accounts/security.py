from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from audit.middleware import blocked_ips
from audit.models import BlockedAddress
from audit.utils import client_ip, log
from siteconfig.models import SecuritySettings

IP_BLOCK_AFTER = 10
# The server's own address. Blocking it would lock out everyone when the site
# sits behind a proxy that is not passing the visitor's address.
NEVER_BLOCK = {"127.0.0.1", "::1", "unknown"}


def note_failure(request, user=None, label="Staff sign in", block=True):
    """
    Counts wrong passwords per account and per address, then locks or blocks.
    Wrong emailed codes pass block=False: each code already stops after a few
    tries, so they are written to the log without counting toward a block.
    """
    security = SecuritySettings.load()
    ip = client_ip(request) or "unknown"
    if user is None:
        log(request, "failed_sign_in", label, "Wrong code" if not block else "Unknown account or wrong password")
    if not block:
        return
    key = f"staff-fail:{ip}"
    count = cache.get(key, 0) + 1
    cache.set(key, count, 60 * 60)
    if user is not None:
        user.failed_logins += 1
        change = f"Wrong password {user.failed_logins} of {security.lock_after}"
        if user.failed_logins >= security.lock_after:
            user.locked_until = timezone.now() + timedelta(minutes=security.lock_minutes)
            user.failed_logins = 0
            change = f"{security.lock_after} wrong passwords, locked {security.lock_minutes} minutes"
        user.save(update_fields=["failed_logins", "locked_until"])
        log(request, "failed_sign_in", label, change, actor=user)
    if security.auto_block and count >= IP_BLOCK_AFTER and ip not in NEVER_BLOCK:
        BlockedAddress.objects.get_or_create(ip=ip, defaults={"reason": f"{IP_BLOCK_AFTER} failed sign ins"})
        cache.delete("audit:blocked")
        blocked_ips()
