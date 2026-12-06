from datetime import timedelta

from django import template
from django.utils import timezone
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()

ICONS = {
    "arrow": "M5 12h14M13 6l6 6-6 6",
    "chev": "M6 9l6 6 6-6",
    "search": "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-3.5-3.5",
    "lock": "M7 11V8a5 5 0 0 1 10 0v3M5 11h14v10H5z",
    "cap": "M2 9l10-5 10 5-10 5zM6 11v5c0 2 12 2 12 0v-5",
    "people": "M9 4.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5M17 6.4a2.6 2.6 0 1 0 0 5.2M16 14.2c2.8.2 4.7 2 5.5 5",
    "news": "M3 7a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v10a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3zM7 9h10M7 13h10M7 17h6",
    "calendar": "M3 8a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v10a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3zM3 10h18M8 3v4M16 3v4",
    "briefcase": "M3 9.5A2.5 2.5 0 0 1 5.5 7h13A2.5 2.5 0 0 1 21 9.5v8a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5zM9 7V5.5A1.5 1.5 0 0 1 10.5 4h3A1.5 1.5 0 0 1 15 5.5V7M3 12h18",
    "star": "M12 3l2.6 5.4 5.9.8-4.3 4.1 1 5.8L12 16.4 6.8 19.1l1-5.8L3.5 9.2l5.9-.8z",
    "globe": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18",
    "home": "M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z",
    "user": "M12 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM4 21c1-4 4-6 8-6s7 2 8 6",
    "join": "M10 4a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM3 21c1-4 3.5-6 7-6 1.4 0 2.6.3 3.6.9M18 14v6M15 17h6",
    "up": "M12 19V5M6 11l6-6 6 6",
    "whatsapp": "M3.5 20.5l1.3-4.2A8.5 8.5 0 1 1 8 19.4zM9 8.6c0-.4.3-.8.7-.8h.6c.3 0 .5.2.6.4l.7 1.6c.1.3 0 .6-.2.8l-.6.6c.6 1.2 1.6 2.2 2.8 2.8l.6-.6c.2-.2.5-.3.8-.2l1.6.7c.2.1.4.3.4.6v.6c0 .4-.4.7-.8.7C12 15.8 9 12.8 9 8.6z",
    "pin": "M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21zM12 7a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z",
    "clock": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2",
    "ticket": "M3 8a2 2 0 0 0 2-2h14a2 2 0 0 0 2 2v2a2 2 0 0 0 0 4v2a2 2 0 0 0-2 2H5a2 2 0 0 0-2-2v-2a2 2 0 0 0 0-4zM10 6v12",
    "cash": "M3 6h18v12H3zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM6 9v.01M18 15v.01",
    "left": "M15 6l-6 6 6 6",
    "reply": "M9 14L4 9l5-5M4 9h10a6 6 0 0 1 6 6v4",
    "stop": "M7 7h10v10H7z",
    "right": "M9 6l6 6-6 6",
    "link": "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1",
    "check": "M5 12l5 5 9-10",
    "phone": "M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z",
    "mail": "M3 5h18v14H3zM4 7l8 6 8-6",
    "bell": "M6 9a6 6 0 1 1 12 0c0 6 2.5 7.5 2.5 7.5h-17S6 15 6 9zM10 19.5a2 2 0 0 0 4 0",
    "chat": "M4 5h16v11H9l-5 4zM8 9.5h8M8 12.5h5",
    "edit": "M4 20h4L19 9l-4-4L4 16zM14 6l4 4",
    "card": "M3 6h18v12H3zM7 10h4M7 14h6M15 10h2",
    "gear": "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1",
    "plus": "M12 5v14M5 12h14",
    "image": "M3 5h18v14H3zM8.5 10a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3zM21 15l-5-5L5 19",
    "file": "M6 3h8l4 4v14H6zM14 3v4h4",
    "heart": "M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z",
    "comment": "M4 5h16v11H9l-5 4z",
    "send": "M4 12l16-8-6 16-2-7z",
    "volume": "M4 9v6h4l5 4V5L8 9zM16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12",
    "mute": "M4 9v6h4l5 4V5L8 9zM16 9l5 6M21 9l-5 6",
    "dots": "M5 12h.01M12 12h.01M19 12h.01",
    "trash": "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13",
    "logout": "M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10",
    "facebook": "M15 3h-2.5A3.5 3.5 0 0 0 9 6.5V9H7v3h2v9h3v-9h2.5l.5-3h-3V6.8c0-.5.3-.8.8-.8H15z",
    "instagram": "M7 3h10a4 4 0 0 1 4 4v10a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V7a4 4 0 0 1 4-4zM12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM17.5 6.5v.01",
    "linkedin": "M4 9h4v11H4zM6 3.5a2 2 0 1 0 0 4 2 2 0 0 0 0-4zM10 9h3.8v1.6c.6-1 1.9-1.9 3.7-1.9 3 0 3.5 2 3.5 4.6V20h-4v-5.8c0-1.4-.1-2.7-1.8-2.7s-2.2 1.3-2.2 2.6V20h-4z",
    "x": "M4 4l16 16M20 4L4 20",
    "youtube": "M3 8.5C3 6 4.5 5 7 5h10c2.5 0 4 1 4 3.5v7c0 2.5-1.5 3.5-4 3.5H7c-2.5 0-4-1-4-3.5zM10 9v6l5-3z",
    "tiktok": "M14 3v11.5a3.5 3.5 0 1 1-3.5-3.5M14 3c.5 2.5 2.5 4.5 5 4.5",
    "bookmark": "M6 4h12v17l-6-4-6 4z",
    "eyeoff": "M3 3l18 18M10.6 10.6a2 2 0 0 0 2.8 2.8M9.9 5.1A10 10 0 0 1 12 5c5 0 9 4.5 10 7a13 13 0 0 1-3 4.2M6.6 6.6C4.2 8 2.6 10.2 2 12c1 2.5 5 7 10 7a9.7 9.7 0 0 0 4.4-1",
    "folder": "M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2.5h8.5A1.5 1.5 0 0 1 21 9v9.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5z",
    "refresh": "M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7",
    "clipboard": "M9 4h6v3H9zM9 5H6v16h12V5h-3M9 12l2 2 4-4M9 17h6",
    "mic": "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM6 11a6 6 0 0 0 12 0M12 17v4",
    "video": "M3 7h12v10H3zM15 10l6-3v10l-6-3",
    "download": "M12 4v12M7 11l5 5 5-5M4 20h16",
    "share": "M14 5l6 6-6 6M20 11H10a6 6 0 0 0-6 6v2",
    "flag": "M5 21V4M5 4h11l-2 4 2 4H5",
    "upload": "M12 16V4M7 9l5-5 5 5M4 20h16",
    "play": "M8 5v14l11-7z",
    "pause": "M7 5h3.5v14H7zM13.5 5H17v14h-3.5z",
    "pushpin": "M9 4h6l-1 6 3 3H7l3-3zM12 13v7",
    "bellOff": "M6 8a6 6 0 0 1 9.5-4.9M18 8c0 7 3 9 3 9H9M13.7 21a2 2 0 0 1-3.4 0M3 3l18 18",
    "ask": "M9.2 9a3 3 0 1 1 4.3 2.7c-.9.4-1.5 1.2-1.5 2.2v.6M12 18v.01",
    "smile": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM8.5 14a4.5 4.5 0 0 0 7 0M9 9.5v.01M15 9.5v.01",
    "like": "M7 11v9H4v-9zM7 11l4-7a2 2 0 0 1 2 2v4h5.5a2 2 0 0 1 2 2.3l-1.2 6A2 2 0 0 1 17.3 20H7",
    "love": "M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z",
    "laugh": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM7.5 13h9a4.5 4.5 0 0 1-9 0zM8.5 9.5l1.5-1 1.5 1M12.5 9.5l1.5-1 1.5 1",
    "celebrate": "M4 20l4-11 7 7zM14 4l1 2M19 5l-2 2M20 10l-2 .5M11 3.5c1.5 1.5 1.5 3.5 0 5",
    "sad": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM8.5 16a4.5 4.5 0 0 1 7 0M9 9.5v.01M15 9.5v.01",
    "thanks": "M12 20s-6.5-3.8-6.5-9A3.6 3.6 0 0 1 12 8.6 3.6 3.6 0 0 1 18.5 11c0 5.2-6.5 9-6.5 9zM12 4v1.5M8 4.8l.8 1.2M16 4.8l-.8 1.2",
    "more": "M5 12h.01M12 12h.01M19 12h.01",
    "undo": "M9 14L4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3",
    "people_add": "M9 4.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM2.5 20c.8-3.6 3.4-5.5 6.5-5.5 1.6 0 3 .5 4.1 1.4M18 13v6M15 16h6",
}


@register.simple_tag
def icon(name, size=20, stroke=2, cls=""):
    path = ICONS.get(name, "")
    return format_html(
        '<svg class="{}" width="{}" height="{}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="{}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="{}"/></svg>',
        cls, size, size, stroke, path,
    )


@register.simple_tag
def logo_mark(variant="light"):
    cap = "#F3E7CF" if variant == "light" else "#6E1423"
    return mark_safe(
        '<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M9.5 21.5a10.5 10.5 0 0 0 21 0" fill="none" stroke="#C9A05A" stroke-width="2.4" stroke-linecap="round"/>'
        f'<path d="M20 5.5l14.5 7-14.5 7-14.5-7z" fill="{cap}"/><path d="M20 12.5l7.6 3.7v4" fill="none" stroke="#C9A05A" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>'
        f'<circle cx="9.5" cy="21.5" r="2.6" fill="#C9A05A"/><circle cx="30.5" cy="21.5" r="2.6" fill="#C9A05A"/><circle cx="20" cy="32" r="3" fill="{cap}"/></svg>'
    )


@register.filter
def initials(name):
    return "".join(part[0] for part in str(name).split()[:2]).upper()


@register.filter
def tsh(value):
    try:
        return f"TSh {int(value):,}"
    except (TypeError, ValueError):
        return "TSh 0"


@register.filter
def short_money(value):
    value = int(value or 0)
    if value >= 1_000_000:
        text = f"{value / 1_000_000:.1f}".rstrip("0").rstrip(".")
        return f"TSh {text}M"
    if value >= 1_000:
        return f"TSh {value // 1000}K"
    return f"TSh {value}"


@register.filter
def ago(value):
    """Short age of a post or comment: now, 5 min, 2 h, 3 d, then the date."""
    if not value:
        return ""
    seconds = (timezone.now() - value).total_seconds()
    if seconds < 60:
        return "now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min"
    if seconds < 86400:
        return f"{int(seconds // 3600)} h"
    if seconds < 7 * 86400:
        return f"{int(seconds // 86400)} d"
    local = timezone.localtime(value)
    return f"{local.day} {local:%b}" if local.year == timezone.localtime().year else f"{local.day} {local:%b %Y}"


@register.filter
def mentions(value):
    """Post, comment and message text with member mentions as links."""
    from feed.mentions import render

    return render(value)


@register.filter
def links(value):
    """Text with web links that open in a new tab, and line breaks kept."""
    from feed.mentions import links as make_links

    return make_links(value)


@register.filter
def reactions_for(message, user):
    from messaging.services import reaction_summary

    return reaction_summary(message, user.pk)


@register.filter
def can_unsend(message, user):
    """The sender can delete a message for everyone for two days."""
    from messaging.services import DELETE_FOR_ALL_HOURS

    return message.sender_id == user.pk and not message.deleted_at and timezone.now() - message.created_at < timedelta(hours=DELETE_FOR_ALL_HOURS)


@register.filter
def wave_bars(message):
    """Bar heights for a voice note, the same every time for the same note."""
    seed, bars = (message.pk or 1) * 2654435761 % 2147483647, []
    for i in range(32):
        seed = (seed * 1103515245 + 12345) % 2147483647
        h = 28 + seed % 72
        bars.append(h // 2 if i < 2 or i > 29 else h)
    return bars


@register.filter
def thumb(fieldfile, size="avatar"):
    """Address of a small copy of a public photo: avatar, card, feed or cover."""
    from alumniconnect.thumbs import SIZES, thumb_url

    return thumb_url(fieldfile, SIZES.get(size, SIZES["avatar"])) if fieldfile else ""


DOC_LABELS = {"pdf": "PDF", "word": "Word", "sheet": "Excel", "slides": "PowerPoint"}


@register.filter
def doc_label(message):
    return DOC_LABELS.get(message.doc_kind) or (message.extension.upper() or "File")


@register.filter
def unmention(value):
    from feed.mentions import plain

    return plain(value)


@register.filter
def duration(seconds):
    """Seconds as minutes and seconds, for voice notes."""
    try:
        seconds = int(seconds)
    except (TypeError, ValueError):
        return ""
    return f"{seconds // 60}:{seconds % 60:02d}"


_ASSET_VERSIONS = {}


@register.simple_tag
def asset(path):
    """The static URL of a CSS or JS file with its change time, so browsers fetch a new copy after each update."""
    import os

    from django.contrib.staticfiles import finders
    from django.templatetags.static import static

    version = _ASSET_VERSIONS.get(path)
    if version is None:
        found = finders.find(path)
        version = str(int(os.path.getmtime(found))) if found else "1"
        _ASSET_VERSIONS[path] = version
    return f"{static(path)}?v={version}"



SHARE_LABELS = {"post": "Post", "job": "Job", "mentor": "Mentor"}


@register.filter
def share_card(m, viewer):
    """The live card for a post, job or mentor shared in a chat, or None when the viewer can no longer see it."""
    from messaging.services import share_card as card_for

    card = card_for(viewer, m.share_kind, m.share_id)
    if card:
        card["label"] = SHARE_LABELS.get(card["kind"], "")
    return card
