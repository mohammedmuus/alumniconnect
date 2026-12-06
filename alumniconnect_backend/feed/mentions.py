import re
import uuid

from django.utils.html import escape
from django.utils.safestring import mark_safe
from django.utils.text import normalize_newlines
from django.urls import reverse
from django.utils.html import urlize

# A mention is kept in the text as @[Full Name](member public id), so the
# name can change later and the link still finds the right person. The
# apps read the same format.
TOKEN = re.compile(r"@\[([^\[\]\n]{1,80})\]\(([0-9a-fA-F-]{36})\)")
MAX_MENTIONS = 10


def _members(ids):
    from accounts.models import User

    clean = []
    for raw in ids:
        try:
            clean.append(uuid.UUID(raw))
        except ValueError:
            continue
    return {str(u.public_id): u for u in User.objects.filter(public_id__in=clean, is_active=True, profile__member_id__isnull=False)}


def clean(text):
    """Keeps mentions of real members, refreshes their names and turns anything else back into plain text."""
    if not text or "@[" not in text:
        return text
    people = _members([m.group(2).lower() for m in TOKEN.finditer(text)][:MAX_MENTIONS * 2])
    seen = []

    def swap(match):
        person = people.get(match.group(2).lower())
        if person is None or (person.pk not in seen and len(seen) >= MAX_MENTIONS):
            return "@" + match.group(1)
        if person.pk not in seen:
            seen.append(person.pk)
        return f"@[{person.get_full_name()}]({person.public_id})"

    return TOKEN.sub(swap, text)


def mentioned(text):
    """The members named in the text, in order, without repeats."""
    if not text or "@[" not in text:
        return []
    found = _members([m.group(2).lower() for m in TOKEN.finditer(text)])
    out, seen = [], set()
    for m in TOKEN.finditer(text):
        person = found.get(m.group(2).lower())
        if person and person.pk not in seen:
            seen.add(person.pk)
            out.append(person)
    return out[:MAX_MENTIONS]


def plain(text):
    """The text with mentions shown as @Name, for emails, notifications and previews."""
    return TOKEN.sub(lambda m: "@" + m.group(1), text or "")


def outward(html):
    """Links in member text open in a new tab and pass no rank or opener."""
    return html.replace('<a href=', '<a target="_blank" rel="nofollow noopener" href=').replace(' rel="nofollow">', '>')


def links(text):
    """Safe HTML with web links made clickable, for messages, bios and descriptions."""
    if not text:
        return ""
    return mark_safe(outward(urlize(normalize_newlines(text), nofollow=True, autoescape=True)).replace("\n", "<br>"))


def render(text):
    """Safe HTML: mentions become links to the member, web links become links, new lines become breaks."""
    if not text:
        return ""
    text = normalize_newlines(text)
    parts, last = [], 0
    for m in TOKEN.finditer(text):
        parts.append(outward(urlize(text[last:m.start()], nofollow=True, autoescape=True)))
        link = reverse("portal:member", args=[m.group(2).lower()])
        parts.append(f'<a class="mention" href="{escape(link)}">@{escape(m.group(1))}</a>')
        last = m.end()
    parts.append(outward(urlize(text[last:], nofollow=True, autoescape=True)))
    return mark_safe("".join(parts).replace("\n", "<br>"))


def notify_mentions(text, by, where, link, can_see=None, before=""):
    """Tells each member named in the text, once. Names already in the earlier version are not told again."""
    from notifications.models import notify

    already = {u.pk for u in mentioned(before)}
    excerpt = plain(text)
    excerpt = excerpt[:200] + ("..." if len(excerpt) > 200 else "")
    told = 0
    for person in mentioned(text):
        if person.pk == by.pk or person.pk in already or (can_see and not can_see(person)):
            continue
        notify(person, "post", f"{by} mentioned you in {where}.", link, actor=by,
               email_subject=f"{by.get_full_name()} mentioned you", button="See it", email_lines=[f"{by.get_full_name()} mentioned you in {where}.", excerpt])
        told += 1
    return told
