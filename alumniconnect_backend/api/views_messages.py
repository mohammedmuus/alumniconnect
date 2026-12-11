import os

from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.http import content_disposition_header
from rest_framework.decorators import api_view, authentication_classes, parser_classes, permission_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny

from accounts.models import User
from alumniconnect import thumbs
from messaging import presence
from messaging.models import Conversation, ConversationState, Message, can_message
from messaging.services import (around, delete_message, links_in, mark_read, member_message, mute, muted_ids, pin, purge, react, search, send_message,
                                shared, undo_delete, unread_total, visible)
from messaging.views import conversation_rows, describe
from network.models import Connection
from notifications.grouping import group_notes
from notifications import prefs
from notifications.prefs import wants
from notifications.models import Notification

from . import serial
from .base import fail, ok, page_of
from .tokens import pulse_key, read_pulse_key

THREAD_PAGE = 40


def _other(request, public_id):
    other = get_object_or_404(User.objects.select_related("profile"), public_id=public_id, is_active=True, profile__member_id__isnull=False)
    if other.pk == request.user.pk:
        return None
    return other


def _quotes(qs):
    return qs.select_related("sender", "conversation", "reply_to__sender", "comment__author", "comment__post").prefetch_related("reactions")


def _since(raw):
    when = parse_datetime(raw or "")
    return when if when and timezone.is_aware(when) else None


# ─────────────────────────────────────────────────────────────
# CONVERSATIONS
# ─────────────────────────────────────────────────────────────
@api_view(["GET"])
def inbox(request):
    """Twenty conversations a page, newest first. ?q finds a name or a line in the messages."""
    page, meta = page_of(request, conversation_rows(request.user, request.query_params.get("q", "")))
    items = describe(page.object_list, request.user)
    return ok({"conversations": [{"member": serial.person(request, c.person), "preview": c.preview, "unread": c.unread,
                                  "last_at": serial.stamp(c.last_at), "pinned": c.pinned, "muted": c.muted} for c in items], **meta})


@api_view(["GET", "POST"])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def thread(request, public_id):
    """GET reads one page of a conversation, newest last; ?before=<id> loads older ones. POST sends a message."""
    me, other = request.user, _other(request, public_id)
    if other is None:
        return fail("Not found.", 404)
    conv = Conversation.find(me, other)
    allowed = can_message(me, other)
    if request.method == "POST":
        if not allowed:
            return fail(f"You can message {other.first_name} once you are connected.", 403)
        msg, error = send_message(me, other, conv, request.data, request.FILES.get("file"))
        if error:
            return fail(error)
        msg = _quotes(Message.objects.filter(pk=msg.pk)).get()
        return ok({"message": serial.message(request, msg, me)}, code=201)
    items, more, newer = [], False, False
    st = None
    if conv:
        mark_read(conv, me)
        purge(conv)
        st = ConversationState.objects.filter(conversation=conv, user=me).first()
        at = request.query_params.get("around", "")
        if at.isdigit():
            # Opens a search result in place, with messages before and after it.
            rows, more = around(conv, me, int(at))
            items = list(_quotes(Message.objects.filter(pk__in=[m.pk for m in rows]).order_by("pk")))
            newer = visible(conv, me).filter(pk__gt=items[-1].pk).exists() if items else False
        else:
            qs = visible(conv, me).order_by("-pk")
            before = request.query_params.get("before", "")
            if before.isdigit():
                qs = qs.filter(pk__lt=int(before))
            rows = list(_quotes(qs)[:THREAD_PAGE + 1])
            more = len(rows) > THREAD_PAGE
            items = rows[:THREAD_PAGE][::-1]
    data = {"member": serial.person(request, other), "allowed": allowed, "has_more": more, "has_newer": newer, "now": serial.stamp(timezone.now()),
            "messages": [serial.message(request, m, me) for m in items], **_presence(me, other, conv),
            "pinned": bool(st and st.pinned_at), "muted": bool(st and st.muted)}
    if not allowed:
        data["state"] = Connection.states(me, [other.pk]).get(other.pk, "none")
    return ok(data)


@api_view(["GET"])
def thread_new(request, public_id):
    """
    Messages that arrived after the last one the app has, how far the other
    person has read, and with ?since=<time> the messages that changed since
    then: reactions and deletions.
    """
    me, other = request.user, _other(request, public_id)
    if other is None:
        return fail("Not found.", 404)
    conv = Conversation.find(me, other)
    after = request.query_params.get("after", "")
    after = int(after) if after.isdigit() else 0
    now = timezone.now()
    if not conv:
        return ok({"messages": [], "seen": 0, "changed": [], "now": serial.stamp(now)})
    items = list(_quotes(visible(conv, me).filter(pk__gt=after).exclude(sender=me)))
    mark_read(conv, me)
    seen = conv.messages.filter(sender=me, read_at__isnull=False).order_by("-pk").values_list("pk", flat=True).first() or 0
    changed = []
    since = _since(request.query_params.get("since"))
    if since:
        changed = list(_quotes(visible(conv, me).filter(updated_at__gt=since, pk__lte=after))[:50])
    return ok({"messages": [serial.message(request, m, me) for m in items], "seen": seen, "now": serial.stamp(now),
               "changed": [serial.message(request, m, me) for m in changed], **_presence(me, other, conv)})


def _presence(me, other, conv):
    state = presence.status(me, other)
    return {"online": state["online"], "last_seen": serial.stamp(state["last_seen"]) if state["last_seen"] else None,
            "status": presence.label(state), "typing": presence.is_typing(conv, other)}


@api_view(["POST"])
def thread_typing(request, public_id):
    """The app says the member is typing; the other side sees it for a few seconds."""
    me, other = request.user, _other(request, public_id)
    conv = Conversation.find(me, other) if other else None
    if conv:
        presence.set_typing(conv, me)
    return ok({})


@api_view(["POST"])
def thread_pin(request, public_id):
    """{"pin": true} pins the conversation to the top of the inbox, false unpins it."""
    me, other = request.user, _other(request, public_id)
    conv = Conversation.find(me, other) if other else None
    if conv is None:
        return fail("Not found.", 404)
    st, error = pin(conv, me, request.data.get("pin") in (True, "true", "1", 1))
    return fail(error) if error else ok({"pinned": bool(st.pinned_at)}, "Pinned." if st.pinned_at else "Unpinned.")


@api_view(["POST"])
def thread_mute(request, public_id):
    """{"for": "8h" | "week" | "off"}."""
    me, other = request.user, _other(request, public_id)
    conv = Conversation.find(me, other) if other else None
    if conv is None:
        return fail("Not found.", 404)
    length = str(request.data.get("for", "off"))
    st = mute(conv, me, length)
    words = {"8h": "Muted for 8 hours.", "week": "Muted for a week."}.get(length, "Notifications are on.")
    return ok({"muted": st.muted, "until": serial.stamp(st.muted_until) if st.muted else None}, words)


@api_view(["GET"])
def thread_search(request, public_id):
    """Messages in one conversation with every word of ?q, twenty a page, newest first."""
    me, other = request.user, _other(request, public_id)
    conv = Conversation.find(me, other) if other else None
    if conv is None:
        return ok({"results": [], "has_more": False, "page": 1, "total": 0})
    page, meta = page_of(request, search(conv, me, request.query_params.get("q", "")), 20)
    return ok({"results": [{"id": m.pk, "mine": m.sender_id == me.pk, "body": m.body[:240], "created_at": serial.stamp(m.created_at)}
                           for m in page.object_list], **meta})


@api_view(["POST"])
def message_react(request, pk):
    """Adds, changes or takes off your reaction to a message."""
    msg = member_message(request.user, pk)
    if msg is None:
        return fail("Not found.", 404)
    error = react(request.user, msg, str(request.data.get("kind", "")))
    if error:
        return fail(error)
    return ok({"message": serial.message(request, _quotes(Message.objects.filter(pk=msg.pk)).get(), request.user)})


@api_view(["POST"])
def message_delete(request, pk):
    """Deletes a message for you, or with everyone=true for both of you."""
    msg = member_message(request.user, pk)
    if msg is None:
        return fail("Not found.", 404)
    everyone = str(request.data.get("everyone", "")).lower() in ("1", "true")
    error = delete_message(request.user, msg, everyone)
    if error:
        return fail(error)
    fresh = _quotes(Message.objects.filter(pk=msg.pk)).get()
    return ok({"message": serial.message(request, fresh, request.user) if everyone else None, "removed": not everyone,
               "note": "Message deleted for everyone." if everyone else "Message deleted for you."})


@api_view(["POST"])
def message_undo(request, pk):
    """Brings back a message deleted in the last two minutes."""
    msg, error = undo_delete(request.user, pk)
    if error:
        return fail(error)
    return ok({"message": serial.message(request, _quotes(Message.objects.filter(pk=msg.pk)).get(), request.user)})


@api_view(["GET"])
def thread_shared(request, public_id):
    """Photos (?kind=media), documents (?kind=docs) or links (?kind=links) in a conversation, twenty a page."""
    me, other = request.user, _other(request, public_id)
    if other is None:
        return fail("Not found.", 404)
    conv = Conversation.find(me, other)
    kind = request.query_params.get("kind", "media")
    kind = kind if kind in ("media", "docs", "links") else "media"
    if not conv:
        return ok({"items": [], "kind": kind, "has_more": False, "page": 1, "total": 0})
    page, meta = page_of(request, _quotes(shared(conv, me, kind, request.query_params.get("q", ""))), 30 if kind == "media" else 20)
    rows = []
    for m in page.object_list:
        row = {"id": m.pk, "mine": m.sender_id == me.pk, "created_at": serial.stamp(m.created_at)}
        if kind == "links":
            row.update({"links": links_in(m.body), "body": m.body})
        else:
            row["file"] = serial.message(request, m, me)["file"]
        rows.append(row)
    return ok({"items": rows, "kind": kind, **meta})


@api_view(["GET"])
def message_file(request, pk):
    msg = member_message(request.user, pk)
    if msg is None or not msg.file or msg.deleted_at:
        return fail("Not found.", 404)
    width = thumbs.size_for(request.GET.get("size"))
    if width and msg.is_image:
        name = thumbs.thumbnail(msg.file, width)
        if name != msg.file.name:
            small = FileResponse(msg.file.storage.open(name, "rb"), content_type="image/jpeg")
            small["Cache-Control"] = "private, max-age=604800"
            return small
    try:
        handle = open(msg.file.path, "rb")
    except (FileNotFoundError, NotImplementedError):
        return fail("Not found.", 404)
    response = FileResponse(handle, content_type=msg.file_type or "application/octet-stream")
    response["Content-Length"] = str(os.path.getsize(msg.file.path))
    response["Content-Disposition"] = content_disposition_header(not (msg.is_image or msg.is_voice), msg.file_name or "file")
    response["Cache-Control"] = "private, max-age=86400"
    response.private_cache = True
    return response


# ─────────────────────────────────────────────────────────────
# NOTIFICATIONS AND BADGES
# The app asks here when it opens, every half minute while it is open
# and in the background on the schedule set in App control. New notes
# show as pop ups on the phone, with no outside push service.
# ─────────────────────────────────────────────────────────────
@api_view(["GET"])
def notifications(request):
    qs = Notification.objects.filter(user=request.user).select_related("actor__profile")
    before = request.query_params.get("before", "")
    if before.isdigit():
        qs = qs.filter(pk__lt=int(before))
    notes = list(qs[:41])
    more = len(notes) > 40
    notes = notes[:40]
    rows = [{**serial.notification(request, n), "text": n.text, "ids": n.ids, "others": n.others, "read": not n.fresh} for n in group_notes(notes)]
    return ok({"notifications": rows, "has_more": more, "before": str(notes[-1].pk) if notes else ""})


@api_view(["POST"])
def notifications_read(request):
    ids = [int(i) for i in request.data.get("ids", []) if str(i).isdigit()] if isinstance(request.data.get("ids"), list) else []
    qs = Notification.objects.filter(user=request.user, read_at__isnull=True)
    if ids:
        qs = qs.filter(pk__in=ids)
    qs.update(read_at=timezone.now())
    return ok({"unread": Notification.objects.filter(user=request.user, read_at__isnull=True).count()})


@api_view(["POST", "DELETE"])
def notification_remove(request, pk):
    raw = request.data.get("also") if request.method == "POST" else request.query_params.get("also", "").split(",")
    also = [int(i) for i in (raw if isinstance(raw, list) else []) if str(i).isdigit()][:50]
    Notification.objects.filter(user=request.user, pk__in=[pk, *also]).delete()
    return ok({"unread": Notification.objects.filter(user=request.user, read_at__isnull=True).count()})


@api_view(["POST"])
def notifications_clear(request):
    Notification.objects.filter(user=request.user).delete()
    return ok({"unread": 0}, "Notifications cleared.")


@api_view(["GET"])
def pulse(request):
    """Badge counts, notes newer than ?after=<id> and unread messages newer than ?msg=<id>, for pop ups."""
    data = _glance(request.user, _num(request, "after"), _num(request, "msg"))
    data["fresh"] = [serial.notification(request, n) for n in data.pop("rows")]
    return ok(data)


@api_view(["GET", "POST"])
def notify_prefs(request):
    """GET lists the notification settings per type. POST {"prefs": {kind: {"push": bool, "email": bool}}} saves them."""
    profile = request.user.profile
    if request.method == "POST":
        return ok({"prefs": prefs.save(profile, request.data.get("prefs") or {})}, "Saved.")
    return ok({"prefs": prefs.as_rows(profile), "channels": [{"key": k, "label": label} for k, label in prefs.CHANNELS]})


@api_view(["POST"])
def pulse_key_new(request):
    """A key the phone keeps for background checks while the app is closed."""
    return ok({"key": pulse_key(request.app_session)})


def _num(request, name):
    raw = request.query_params.get(name, "")
    return int(raw) if raw.isdigit() else 0


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def pulse_peek(request):
    """
    What the phone shows in the notification bar when the app is closed:
    badge counts, notes newer than ?after=<id> and messages newer than
    ?msg=<id>. Read only, from the X-Pulse-Key header. Nothing is marked read.
    """
    session = read_pulse_key(request.headers.get("X-Pulse-Key", ""))
    if session is None:
        return fail("Please sign in again.", 401)
    data = _glance(session.user, _num(request, "after"), _num(request, "msg"))
    data["notes"] = [{"id": n.pk, "kind": n.kind, "text": n.text, "target": serial.target(n.link)} for n in data.pop("rows")]
    return ok(data)


def _glance(user, after, msg_after):
    """Counts, unread notes after one id and unread messages after another. Nothing is marked read."""
    qs = Notification.objects.filter(user=user)
    mine = Message.objects.filter(Q(conversation__user_a=user) | Q(conversation__user_b=user) | Q(conversation__group__members__user=user))
    chats = []
    profile = getattr(user, "profile", None)
    if msg_after and wants(profile, "message", "push"):
        rows = (mine.filter(pk__gt=msg_after, read_at__isnull=True, deleted_at__isnull=True).exclude(sender=user).exclude(hidden_for=user)
                .exclude(conversation_id__in=muted_ids(user))
                .select_related("sender", "conversation__group").order_by("pk")[:5])
        chats = [{"id": m.pk, "from": f"{m.sender.get_full_name()} in {m.conversation.group.name}" if m.conversation.group_id else m.sender.get_full_name(),
                  "person": str(m.sender.public_id), "group": str(m.conversation.group.public_id) if m.conversation.group_id else "",
                  "preview": m.preview()[:120]} for m in rows]
    return {
        "messages": unread_total(user), "notifications": qs.filter(read_at__isnull=True).count(),
        "invitations": Connection.objects.filter(to_user=user, status="pending").count(),
        "latest": qs.values_list("pk", flat=True).first() or 0,
        "latest_message": mine.order_by("-pk").values_list("pk", flat=True).first() or 0,
        "rows": [n for n in qs.filter(pk__gt=after, read_at__isnull=True).select_related("actor__profile").order_by("pk")[:10]
                 if wants(profile, n.kind, "push")] if after else [],
        "chats": chats,
    }
