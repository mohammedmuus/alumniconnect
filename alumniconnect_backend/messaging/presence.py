"""
Online, last seen and typing. Last seen follows WhatsApp: a member who
hides theirs does not see anyone else's either.
"""
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

ONLINE_FOR = timedelta(seconds=75)
TYPING_SECONDS = 6


def touch(user):
    """Notes that the member is using the site or the app, at most once a minute."""
    if not getattr(user, "is_authenticated", False):
        return
    key = f"seen:{user.pk}"
    if cache.get(key):
        return
    cache.set(key, 1, 45)
    from profiles.models import Profile

    Profile.objects.filter(user_id=user.pk).update(last_active_at=timezone.now())


def set_typing(conv, user):
    cache.set(f"typing:{conv.pk}:{user.pk}", 1, TYPING_SECONDS)


def is_typing(conv, user):
    return bool(conv and cache.get(f"typing:{conv.pk}:{user.pk}"))


def status(viewer, other):
    """{"online": bool, "last_seen": datetime or None} as the viewer may see it."""
    mine, theirs = getattr(viewer, "profile", None), getattr(other, "profile", None)
    if not (mine and theirs and mine.show_last_seen and theirs.show_last_seen and theirs.last_active_at):
        return {"online": False, "last_seen": None}
    online = timezone.now() - theirs.last_active_at < ONLINE_FOR
    return {"online": online, "last_seen": None if online else theirs.last_active_at}


def label(state):
    """Words for the chat header."""
    if state["online"]:
        return "Online"
    seen = state["last_seen"]
    if not seen:
        return ""
    local, today = timezone.localtime(seen), timezone.localdate()
    if local.date() == today:
        return f"Last seen today at {local:%H:%M}"
    if local.date() == today - timedelta(days=1):
        return f"Last seen yesterday at {local:%H:%M}"
    return f"Last seen {local:%d %b} at {local:%H:%M}"
