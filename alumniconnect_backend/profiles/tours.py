"""
The short tour a member sees the first time they open the portal or the
app, and the update tour shown once after the alumni office publishes
what changed. Each is skippable and never shows again once closed.
"""
from django.utils import timezone

FIRST_STEPS = [
    {"icon": "home", "title": "Welcome to Alumni Connect", "text": "This is the network for people who studied at our schools. Here is a quick look around."},
    {"icon": "people", "title": "Find your classmates", "text": "Search for people from your class and connect. Messages open once they accept."},
    {"icon": "calendar", "title": "Events and jobs", "text": "Reunions, meetups and jobs shared by members all show here. Register or apply in a few taps."},
    {"icon": "chat", "title": "Chats and groups", "text": "Message someone directly, or start a group for your class or for people you are connected to."},
    {"icon": "bell", "title": "Choose what reaches you", "text": "Pick the topics you like and which notifications you get in Settings. You can change them any time."},
]
MAX_STEPS = 5


def news_steps(control):
    lines = [line.strip() for line in (control.news_steps or "").splitlines() if line.strip()]
    return [{"icon": "star", "title": control.news_title or "What is new", "text": line[:220]} for line in lines[:MAX_STEPS]]


def state(profile, platform):
    """{"first": [steps] or [], "news": {"version", "steps"} or None} for one member on "web" or "app"."""
    from siteconfig.models import AppControl

    seen = profile.tours or {}
    first = [] if seen.get(platform) else FIRST_STEPS
    news = None
    control = AppControl.load()
    if control.news_version and int(seen.get("news", 0) or 0) < control.news_version and not first:
        steps = news_steps(control)
        if steps:
            news = {"version": control.news_version, "steps": steps}
    return {"first": first, "news": news}


def done(profile, which):
    """Marks the first tour on "web" or "app", or the update tour ("news"), as seen."""
    from siteconfig.models import AppControl

    seen = dict(profile.tours or {})
    if which in ("web", "app"):
        seen[which] = timezone.now().date().isoformat()
        # Someone new sees the welcome tour, not the list of changes made before they joined.
        seen.setdefault("news", AppControl.load().news_version)
    elif which == "news":
        seen["news"] = AppControl.load().news_version
    else:
        return
    profile.tours = seen
    profile.save(update_fields=["tours"])
