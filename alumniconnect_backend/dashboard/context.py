from django.conf import settings
from django.urls import reverse

from events.models import Event
from feed.models import PostReport
from network.models import MemberReport
from profiles.models import Profile
from siteconfig.models import ContactMessage

# key, label, url name, area, icon path
NAV = [
    ("Main", [
        ("overview", "Overview", "dashboard:overview", None, "M3 13h8V3H3zM13 21h8V11h-8zM3 21h8v-6H3zM13 3v6h8V3z"),
        ("members", "Members", "dashboard:members_by_school", "members", "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c.8-4 3.6-6 7-6s6.2 2 7 6M17 11a3 3 0 1 0 0-6M18 15c2.4.4 3.6 2.3 4 6"),
        ("schools", "Schools", "dashboard:schools", "members", "M2 9l10-5 10 5-10 5zM6 11v5c0 2 12 2 12 0v-5"),
        ("approvals", "Approvals", "dashboard:approvals", "members", "M9 11l3 3 8-8M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9"),
    ]),
    ("Community", [
        ("events", "Events", "dashboard:events", "events", "M3 6h18v14H3zM3 10h18M8 4v4M16 4v4"),
        ("report", "Events report", "dashboard:events_report", "events", "M4 20V10M10 20V4M16 20v-7M22 20H2"),
        ("applications", "Applications", "dashboard:applications", "content", "M9 4h6l1 2h3v14H5V6h3zM9 11h6M9 15h4"),
        ("work", "Hiring and mentoring", "dashboard:work", "content", "M4 7h16v12H4zM9 7V5h6v2M4 12h16M11 12v2h2v-2"),
        ("inbox", "Messages", "dashboard:inbox", "content", "M4 5h16v14H4zM4 7l8 6 8-6"),
        ("posts", "Member posts", "dashboard:posts", "content", "M4 5h16v11H9l-5 4zM8 9.5h8M8 12.5h5"),
        ("content", "Content", "dashboard:content_home", "content", "M5 4h14v16H5zM8 8h8M8 12h8M8 16h5"),
        ("interests", "Interests", "dashboard:interests", "content", "M12 21s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 11c0 5.6-7 10-7 10zM9 11h6"),
        ("giving", "Giving", "dashboard:giving", "giving", "M12 21s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 11c0 5.6-7 10-7 10z"),
    ]),
    ("Platform", [
        ("app", "App control", "dashboard:app_control", "app", "M8 3h8a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM11 18h2"),
        ("site", "Site settings", "dashboard:site_settings", "site", "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-2.9-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 3 15a2 2 0 1 1 0-4 1.7 1.7 0 0 0 1.6-2l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.7 1.7 0 0 0 9 4.6V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 2.9 1.2l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1A1.7 1.7 0 0 0 19.4 9H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 2z"),
        ("staff", "Users and groups", "dashboard:staff", "staff", "M16 11a4 4 0 1 0-8 0 4 4 0 0 0 8 0zM4 21c.9-4 4-6 8-6s7.1 2 8 6"),
        ("security", "Security", "dashboard:security", "security", "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"),
        ("audit", "Audit log", "dashboard:audit", "audit", "M4 4h16v16H4zM8 9h8M8 13h8M8 17h4"),
        ("backups", "Backups", "dashboard:backups", "superuser", "M4 7h16v4H4zM4 11v7h16v-7M9 15h6M12 3v4"),
    ]),
]
PHONE_TABS = ["overview", "members", "events", "giving"]
MORE_ICON = "M5 12h.01M12 12h.01M19 12h.01"


def nav(request):
    prefix = f"/{settings.MANAGEMENT_PATH}/"
    user = getattr(request, "user", None)
    if not request.path.startswith(prefix) or not user or not user.is_authenticated or not user.is_staff:
        return {}
    match = request.resolver_match
    current = getattr(request, "nav_key", None)
    if current is None and match:
        name = match.url_name or ""
        current = next((key for key, words in [
            ("schools", ("school",)), ("approvals", ("approval",)), ("report", ("events_report",)), ("members", ("member",)), ("events", ("event", "registration")),
            ("content", ("content",)), ("interests", ("interest",)), ("work", ("work",)), ("posts", ("post",)), ("inbox", ("inbox",)), ("applications", ("application",)), ("giving", ("giving", "campaign", "donation", "pledge", "bank")), ("app", ("app_control",)), ("site", ("site_settings",)),
            ("staff", ("staff", "group")), ("security", ("security",)), ("backups", ("backup",)), ("audit", ("audit",)), ("overview", ("overview",)),
        ] if any(name.startswith(w) for w in words)), "overview")
    pending = Event.objects.filter(status="pending").count() if user.can("events") else 0
    reported = PostReport.objects.filter(resolved_at__isnull=True).values("post").distinct().count() if user.can("content") else 0
    people_reported = MemberReport.objects.filter(resolved_at__isnull=True).count() if user.can("members") else 0
    unread = ContactMessage.objects.filter(handled_at__isnull=True).count() if user.can("content") else 0
    waiting = Profile.objects.filter(approved_at__isnull=True, user__is_active=True).exclude(member_id=None).count() if user.can("members") else 0
    groups, flat = [], []
    for title, items in NAV:
        shown = []
        for key, label, url, area, icon in items:
            if area == "superuser" and not user.is_superuser:
                continue
            if area and area != "superuser" and not user.can(area):
                continue
            entry = {"key": key, "label": label, "url": reverse(url), "icon": icon, "on": key == current, "count": pending if key == "events" and pending else (reported if key == "posts" and reported else (people_reported if key == "members" and people_reported else (waiting if key == "approvals" and waiting else (unread if key == "inbox" and unread else None))))}
            shown.append(entry)
            flat.append(entry)
        if shown:
            groups.append({"title": title, "items": shown})
    tabs = [e for e in flat if e["key"] in PHONE_TABS][:4]
    tab_keys = [t["key"] for t in tabs]
    return {"nav_groups": groups, "nav_flat": flat, "nav_tabs": tabs, "nav_more_icon": MORE_ICON,
            "nav_current": current, "nav_tab_index": tab_keys.index(current) if current in tab_keys else len(tabs)}
