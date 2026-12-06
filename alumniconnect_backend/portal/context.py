from messaging.models import unread_count
from network.models import Connection
from notifications.models import Notification

NAV = [
    ("home", "Home", "/portal/home/", "home"),
    ("network", "Network", "/portal/network/", "people"),
    ("mentoring", "Mentoring", "/portal/mentoring/", "star"),
    ("events", "Events", "/portal/events/", "calendar"),
    ("jobs", "Jobs", "/portal/jobs/", "briefcase"),
    ("messages", "Messages", "/portal/messages/", "chat"),
]
HIRING = ("hiring", "Hiring", "/portal/hiring/", "clipboard")
MENTORSHIP = ("mentorship", "Mentorship", "/portal/mentorship/", "user")
EVENTDESK = ("eventdesk", "Event desk", "/portal/event-management/", "flag")
DOCK = ["home", "network", "events", "jobs", "messages"]


def portal(request):
    if not request.path.startswith("/portal/") or not getattr(request, "user", None) or not request.user.is_authenticated:
        return {}
    counts = getattr(request, "_portal_counts", None)
    if counts is None:
        counts = {}
        counts["unread_messages"] = unread_count(request.user)
        counts["unread_notes"] = Notification.objects.filter(user=request.user, read_at__isnull=True).count()
        counts["invite_count"] = Connection.objects.filter(to_user=request.user, status="pending").count()
        request._portal_counts = counts
    profile = getattr(request.user, "profile", None)
    tools = counts.get("tools")
    if tools is None:
        tools = counts["tools"] = workspaces(request.user, profile)
    after = {"mentoring": MENTORSHIP, "events": EVENTDESK, "jobs": HIRING}
    nav = []
    for item in NAV:
        nav.append(item)
        if item[0] in after and after[item[0]][0] in tools:
            nav.append(after[item[0]])
    tour = None
    if request.method == "GET" and profile is not None and profile.approved_at and "X-Requested-With" not in request.headers:
        from profiles.tours import state

        found = state(profile, "web")
        if found["first"]:
            tour = {"which": "first", "steps": found["first"]}
        elif found["news"]:
            tour = {"which": "news", "steps": found["news"]["steps"]}
    return {"portal_tour": tour, "portal_nav": nav, "portal_dock": [n for n in NAV if n[0] in DOCK], "nav_wide": len(nav) == 7, "nav_wider": len(nav) > 7,
            "portal_tools": tools, **_approval(profile), **{k: v for k, v in counts.items() if k != "tools"}}


def _approval(profile):
    """Waiting members see a notice; representatives see how many classmates wait for them."""
    from profiles.approval import admin_contact, reps_for, waited_long, waiting_for

    if profile is None:
        return {}
    if not profile.approved:
        long_wait = waited_long(profile)
        return {"pending": True, "pending_long": long_wait, "pending_reps": list(reps_for(profile)[:6]) if long_wait else [],
                "admin_contact": admin_contact()}
    if profile.is_rep:
        return {"waiting_count": waiting_for(profile).count()}
    return {}


def workspaces(user, profile):
    """The work menus a member sees: hiring for job posters, mentorship for mentors, event management for organisers."""
    from events.models import Event
    from mentoring.models import MentorOffer

    tools = []
    if user.is_superuser or getattr(profile, "posts_jobs", False):
        tools.append("hiring")
    if user.is_superuser or getattr(profile, "mentors", False) or MentorOffer.objects.filter(mentor=user).exists():
        tools.append("mentorship")
    if user.is_superuser or Event.objects.filter(created_by=user).exists():
        tools.append("eventdesk")
    return tools
