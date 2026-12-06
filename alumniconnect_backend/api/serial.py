import re

from django.urls import reverse
from django.utils import timezone

from alumniconnect.thumbs import SIZES, thumb_url

from feed.mentions import TOKEN, plain


# ─────────────────────────────────────────────────────────────
# SHAPES THE APP READS
# Plain dictionaries, built in one place so the web portal and the app
# always describe a member, a post or a message the same way.
# ─────────────────────────────────────────────────────────────
def stamp(value):
    return timezone.localtime(value).isoformat() if value else None


def url(request, path):
    return request.build_absolute_uri(path) if path else ""


def photo(request, profile, size="avatar"):
    """A small copy for lists and chat; size=None gives the full photo."""
    if profile is None or not profile.photo:
        return ""
    return url(request, thumb_url(profile.photo, SIZES[size]) if size else profile.photo.url)


def person(request, user, state=None):
    """A small member card: enough for lists, comments and chat headers."""
    profile = getattr(user, "profile", None)
    data = {
        "id": str(user.public_id), "name": user.get_full_name(), "first_name": user.first_name, "initials": user.initials,
        "photo": photo(request, profile), "photo_full": photo(request, profile, None), "member_id": getattr(profile, "member_id", "") or "",
        "class_label": getattr(profile, "class_label", "") or "", "headline": getattr(profile, "headline", "") or "",
        "city": getattr(profile, "city", "") or "",
    }
    if state is not None:
        data["state"] = state
    return data


def school(request, s):
    return {"id": s.pk, "name": s.name, "code": s.code, "logo": url(request, s.logo.url) if s.logo else ""}


def profile_detail(request, profile, viewer, state="none", connections=0, offer=None):
    """
    A member's full profile. A private profile shows only the name, photos
    and connections to members who are not connected; posts still follow
    each post's own audience.
    """
    user = profile.user
    own = viewer.pk == user.pk
    hidden = profile.private_profile and not own and state != "connected"
    data = person(request, user, state if not own else None)
    data.update({
        "own": own, "connections": connections, "private": profile.private_profile, "locked": hidden,
        "cover": url(request, thumb_url(profile.cover, SIZES["cover"])) if profile.cover else "",
        "asked": hidden and _asked(viewer, user),
    })
    if hidden:
        data.update({"headline": "", "class_label": "", "city": ""})
        return data
    data.update({
        "bio": profile.bio, "country": profile.country,
        "field": profile.field.name if profile.field_id else "",
        "workplace": profile.workplace if own or profile.show_workplace else "",
        "email": user.email if own or (profile.show_email and state == "connected") else "",
        "phone": user.phone if own or (profile.show_phone and state == "connected") else "",
        "olevel": {"school": school(request, profile.olevel_school), "year": profile.olevel_year} if profile.olevel_school_id else None,
        "alevel": {"school": school(request, profile.alevel_school), "year": profile.alevel_year} if profile.alevel_school_id else None,
        "posts_jobs": profile.posts_jobs, "mentors": profile.mentors,
        "offer": {"topics": offer.topic_list, "about": offer.about, "mode": offer.get_mode_display(), "available": offer.available} if offer else None,
    })
    if own:
        data["approval"] = approval_state(request, profile)
        from profiles.tours import state as tour_state

        data["tour"] = tour_state(profile, "app")
        data["cv_name"] = profile.cv_name if profile.cv else ""
        data["settings"] = {k: getattr(profile, k) for k in ("private_profile", "show_email", "show_phone", "show_workplace", "show_in_search", "show_last_seen", "email_notes", "posts_jobs", "mentors")}
        data["field_id"] = profile.field_id
        data["olevel_school_id"], data["alevel_school_id"] = profile.olevel_school_id, profile.alevel_school_id
        data.update({"headline": profile.headline, "workplace": profile.workplace, "city": profile.city, "phone": user.phone,
                     "first_name": user.first_name, "last_name": user.last_name})
    return data


def _asked(viewer, user):
    from network.models import Connection

    return Connection.objects.filter(from_user=viewer, to_user=user, asked_profile=True).exists()


def rich_text(value):
    """Text plus the members it mentions, so the app can draw each @Name as a link."""
    if not value:
        return {"text": "", "raw": "", "mentions": []}
    names = [{"name": m.group(1), "id": m.group(2).lower()} for m in TOKEN.finditer(value)]
    return {"text": plain(value), "raw": value, "mentions": names}


def media(request, m):
    return {"id": str(m.pk), "kind": m.kind, "name": m.name, "size": m.size, "width": m.width, "height": m.height, "seconds": m.seconds,
            "url": url(request, reverse("api:post_file", args=[m.pk])),
            "thumb": url(request, reverse("api:post_file", args=[m.pk])) + "?size=hd" if m.kind == "image" else ""}


def post(request, p, viewer):
    items = list(p.media.all())
    return {
        "id": str(p.pk), "author": person(request, p.author), "kind": p.kind, "status": p.status, "audience": p.audience,
        "body": rich_text(p.body), "hidden_reason": p.hidden_reason if p.status == "hidden" else "",
        "media": [media(request, m) for m in items],
        "job": {"id": p.job_id, "title": p.job.title, "location": p.job.location, "kind": p.job.get_kind_display()} if p.job_id else None,
        "event": {"slug": p.event.slug, "title": p.event.title, "place": p.event.place, "starts_at": stamp(p.event.starts_at)} if p.event_id else None,
        "like_count": p.like_count, "comment_count": p.comment_count, "liked": bool(getattr(p, "liked", False)), "saved": bool(getattr(p, "saved", False)),
        "mine": p.author_id == viewer.pk, "published_at": stamp(p.published_at), "edited_at": stamp(p.edited_at),
        "share_url": url(request, reverse("feed:detail", args=[p.pk])),
    }


def comment(request, c, viewer, post_author_id):
    return {
        "id": c.pk, "parent": c.parent_id, "author": person(request, c.author), "body": rich_text(c.body),
        "like_count": c.like_count, "liked": bool(getattr(c, "liked", False)), "created_at": stamp(c.created_at),
        "can_delete": viewer.pk in (c.author_id, post_author_id), "mine": c.author_id == viewer.pk, "hit": bool(getattr(c, "hit", False)),
        "replies": [comment(request, r, viewer, post_author_id) for r in getattr(c, "reply_list", [])],
    }


def message(request, m, viewer):
    from website.templatetags.ui import can_unsend
    from messaging.services import reaction_summary

    data = {
        "id": m.pk, "mine": m.sender_id == viewer.pk, "kind": m.kind, "body": m.body, "created_at": stamp(m.created_at),
        "read": m.read_at is not None, "file": None, "reply_to": None, "comment": None,
        "deleted": m.deleted_at is not None, "reactions": reaction_summary(m, viewer.pk), "can_unsend": can_unsend(m, viewer),
    }
    if m.deleted_at:
        data.update({"kind": "text", "body": "", "reactions": []})
        return data
    if m.file:
        data["file"] = {"name": m.file_name, "type": m.file_type, "seconds": m.seconds, "url": url(request, reverse("api:message_file", args=[m.pk])),
                        "size": m.size_label, "doc": m.doc_kind if m.kind == "file" else "",
                        "thumb": url(request, reverse("api:message_file", args=[m.pk])) + "?size=feed" if m.kind == "image" else ""}
    if m.reply_to_id and m.reply_to:
        data["reply_to"] = {"id": m.reply_to_id, "who": "You" if m.reply_to.sender_id == viewer.pk else m.reply_to.sender.first_name, "preview": m.reply_to.preview()}
    if m.comment_id and m.comment:
        data["comment"] = {"id": m.comment_id, "post": str(m.comment.post_id), "author": m.comment.author.get_full_name(), "text": plain(m.comment.body)[:300]}
    if m.share_kind:
        from messaging.services import share_card

        card = share_card(viewer, m.share_kind, m.share_id)
        data["share"] = {"kind": m.share_kind, "id": m.share_id, "title": card["title"], "line": card["line"]} if card else {"kind": m.share_kind, "gone": True}
    if getattr(m.conversation, "group_id", None) and m.sender_id != viewer.pk:
        data["sender"] = {"id": str(m.sender.public_id), "name": m.sender.get_full_name(), "initials": m.sender.initials}
    return data


def group(g, size=None, request=None):
    photo = ""
    if g.photo and request is not None:
        from django.core import signing

        # Signed, so the phone can load it like any picture; the signature only opens this one photo and runs out.
        token = signing.dumps(g.photo.name, salt="group-photo")
        photo = url(request, reverse("api:group_photo", args=[g.public_id])) + f"?size=avatar&t={token}"
    return {"id": str(g.public_id), "name": g.name, "kind": g.kind, "initials": g.initials, "limit": g.limit, "about": g.about, "photo": photo,
            "size": size if size is not None else g.members.count(), "batch": g.batch_label}


# Notification links point at web pages. The app turns them into screens.
ROUTES = [
    (re.compile(r"^/portal/posts/([0-9a-f-]{36})/(?:#c-(\d+))?$"), "post"),
    (re.compile(r"^/portal/messages/to/([0-9a-f-]{36})/$"), "chat"),
    (re.compile(r"^/portal/messages/g/([0-9a-f-]{36})/$"), "group"),
    (re.compile(r"^/portal/messages/join/([A-Za-z0-9_-]{6,20})/$"), "group_join"),
    (re.compile(r"^/portal/members/([0-9a-f-]{36})/$"), "member"),
    (re.compile(r"^/portal/network/$"), "network"),
    (re.compile(r"^/portal/events/([\w-]+)/ticket/$"), "ticket"),
    (re.compile(r"^/portal/events/([\w-]+)/$"), "event"),
    (re.compile(r"^/portal/events/$"), "events"),
    (re.compile(r"^/portal/jobs/(\d+)/$"), "job"),
    (re.compile(r"^/portal/jobs/(\d+)/applicants/$"), "hiring_board"),
    (re.compile(r"^/portal/jobs/$"), "jobs"),
    (re.compile(r"^/portal/approvals/$"), "approvals"),
    (re.compile(r"^/portal/hiring/interviews/(\d+)/$"), "interview"),
    (re.compile(r"^/portal/hiring/tests/(\d+)/$"), "hiring_test"),
    (re.compile(r"^/portal/invites/(\d+)/$"), "invite"),
    (re.compile(r"^/portal/invites/$"), "invites"),
    (re.compile(r"^/portal/tests/(\d+)/$"), "test"),
    (re.compile(r"^/portal/mentorship/programmes/(\d+)/$"), "programme"),
    (re.compile(r"^/portal/mentoring/"), "mentoring"),
]


def target(link):
    path, _, anchor = (link or "").partition("#")
    full = path + (f"#{anchor}" if anchor else "")
    for pattern, screen in ROUTES:
        found = pattern.match(full) or pattern.match(path)
        if found:
            ids = [g for g in found.groups() if g]
            return {"screen": screen, "id": ids[0] if ids else None, "extra": ids[1] if len(ids) > 1 else None}
    return {"screen": "home", "id": None, "extra": None}


def notification(request, n):
    return {"id": n.pk, "kind": n.kind, "text": n.text, "read": n.read_at is not None, "created_at": stamp(n.created_at),
            "actor": person(request, n.actor) if n.actor_id else None, "target": target(n.link), "link": n.link}


# ─────────────────────────────────────────────────────────────
# EVENTS, JOBS, WORK AND GIVING
# ─────────────────────────────────────────────────────────────
def event(request, e, going=None):
    return {
        "id": str(e.pk), "slug": e.slug, "title": e.title, "type": e.event_type.name if e.event_type_id else "", "type_id": e.event_type_id,
        "colour": e.event_type.colour if e.event_type_id else "", "description": e.description,
        "cover": url(request, e.cover.url) if e.cover else "", "starts_at": stamp(e.starts_at), "ends_at": stamp(e.ends_at),
        "place": e.place, "online_link": e.online_link, "capacity": e.capacity, "fee": e.fee, "payment_mode": e.payment_mode,
        "pay_when": e.pay_when, "status": e.status, "review_note": e.review_note if e.status == "rejected" else "",
        "going": going if going is not None else getattr(e, "going", None) or 0, "places_left": e.places_left,
        "organiser": {"name": e.organiser_name, "network": e.get_organiser_network_display() if e.organiser_network else "", "network_key": e.organiser_network,
                      "number": e.organiser_number}
        if e.payment_mode == "organiser" else None,
        "share_url": url(request, reverse("website:event_detail", args=[e.slug])) if e.status == "published" else "",
    }


def registration(r):
    return {"id": str(r.pk), "name": r.name, "member_id": r.member_id, "phone": r.phone, "email": r.email, "people": r.people,
            "status": r.status, "payment_status": r.payment_status, "amount": r.amount, "reference": r.payment_reference,
            "ticket_code": r.ticket_code, "created_at": stamp(r.created_at)}


def job(request, j, viewer):
    return {
        "id": j.pk, "title": j.title, "workplace": j.workplace, "logo": url(request, j.logo.url) if j.logo else "", "location": j.location,
        "kind": j.kind, "kind_label": j.get_kind_display(), "work_mode": j.work_mode, "work_mode_label": j.get_work_mode_display(),
        "description": j.description, "apply_link": j.apply_link, "closes_on": j.closes_on.isoformat() if j.closes_on else None,
        "status": j.status, "created_at": stamp(j.created_at), "mine": j.owner_id == viewer.pk,
        "owner": person(request, j.owner) if j.owner_id and hasattr(j.owner, "profile") else None,
        "applicants": getattr(j, "applicants", None), "saved": bool(getattr(j, "saved", False)),
    }


def application(request, a, with_cv=False):
    data = {"id": a.pk, "status": a.status, "status_label": a.get_status_display(), "note": a.note, "created_at": stamp(a.created_at),
            "score": a.score, "detail": a.score_detail or {}, "applicant": person(request, a.applicant), "has_cv": bool(a.cv)}
    if with_cv and a.cv:
        data["cv_url"] = url(request, reverse("api:cv_file", args=[a.pk]))
    return data


def slot(s, taken=None):
    return {"id": s.pk, "starts_at": stamp(s.starts_at), "ends_at": stamp(s.ends_at), "capacity": s.capacity,
            "taken": taken if taken is not None else getattr(s, "taken_n", None)}


def session(request, s, viewer, link_visible=True):
    return {
        "id": s.pk, "kind": s.kind, "kind_label": s.get_kind_display(), "title": s.title, "mode": s.mode,
        "meeting_link": s.meeting_link if link_visible else "", "venue": s.venue, "map_url": s.map_url, "notes": s.notes,
        "job": {"id": s.job_id, "title": s.job.title, "workplace": s.job.workplace} if s.job_id else None,
        "owner": person(request, s.owner), "mine": s.owner_id == viewer.pk, "cancelled": s.cancelled_at is not None,
        "created_at": stamp(s.created_at),
    }


def campaign(request, c):
    return {"id": c.pk, "slug": c.slug, "title": c.title, "summary": c.summary, "description": c.description, "goal": c.goal,
            "raised": c.raised, "percent": c.percent, "givers": c.givers, "complete": c.is_complete,
            "impact": {"label": c.impact_label, "value": c.impact_value} if c.impact_label else None,
            "cover": url(request, c.cover.url) if c.cover else "", "share_url": url(request, c.get_absolute_url())}


def pledge(p):
    return {"id": str(p.pk), "reference": p.reference, "campaign": p.campaign.title, "amount": p.amount, "channel": p.channel,
            "channel_label": p.get_channel_display(), "status": p.status, "status_label": p.get_status_display(), "created_at": stamp(p.created_at)}


def approval_state(request, profile):
    """For the member's own profile: whether they wait for approval, and for representatives how many classmates wait."""
    from profiles.approval import admin_contact, reps_for, waited_long, waiting_for

    if not profile.approved:
        long_wait = waited_long(profile)
        return {"approved": False, "long_wait": long_wait, "admin": admin_contact(),
                "reps": [person(request, r.user) for r in reps_for(profile)[:6]] if long_wait else []}
    return {"approved": True, "is_rep": profile.is_rep, "waiting": waiting_for(profile).count() if profile.is_rep else 0}
