import logging
import os

from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import Count, F, OuterRef, Q, Subquery
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.http import urlencode
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_GET, require_POST

from accounts.models import User
from alumniconnect import thumbs
from alumniconnect.queries import keep
from emails.utils import send_branded
from network.models import REPORT_REASONS, Connection
from notifications.prefs import wants

from .models import Conversation, ConversationState, Message, can_message
from . import presence
from .services import around, delete_message, links_in, member_message, mute, pin, purge, react, search, send_message, shared, undo_delete, visible
from .services import shareable_comment as _shareable_comment

log = logging.getLogger(__name__)

THREAD_PAGE = 40
CONV_PAGE = 20


def conversation_rows(user, q=""):
    """The member's conversations, newest first, with the last line and the unread count. ?q finds a name or a line."""
    last = Message.objects.filter(conversation=OuterRef("pk")).exclude(hidden_for=user).order_by("-created_at")
    qs = (Conversation.of(user).exclude(last_at=None)
          .select_related("user_a__profile", "user_b__profile")
          .annotate(last_body=Subquery(last.values("body")[:1]), last_file=Subquery(last.values("file_name")[:1]),
                    last_comment=Subquery(last.values("comment_id")[:1]),
                    last_sender=Subquery(last.values("sender_id")[:1]), last_deleted=Subquery(last.values("deleted_at")[:1]),
                    unread=Count("messages", filter=Q(messages__read_at__isnull=True) & ~Q(messages__sender=user)))
          .annotate(pinned_at=Subquery(ConversationState.objects.filter(conversation=OuterRef("pk"), user=user).values("pinned_at")[:1]),
                    muted_until=Subquery(ConversationState.objects.filter(conversation=OuterRef("pk"), user=user).values("muted_until")[:1]))
          .order_by(F("pinned_at").desc(nulls_last=True), "-last_at", "-pk"))
    for word in (q or "").strip()[:80].split()[:4]:
        other_named = (Q(user_a__first_name__icontains=word) | Q(user_a__last_name__icontains=word)) & ~Q(user_a=user)
        other_named |= (Q(user_b__first_name__icontains=word) | Q(user_b__last_name__icontains=word)) & ~Q(user_b=user)
        qs = qs.filter(other_named | Q(messages__body__icontains=word)).distinct()
    return qs


def describe(items, user):
    items = list(items)
    for c in items:
        c.person = c.other(user)
        c.preview = c.last_body or ("Sent a voice note" if c.last_file == "Voice note" else f"Sent {c.last_file}" if c.last_file else "Shared a comment" if c.last_comment else "")
        if c.last_deleted:
            c.preview = "Message deleted"
        if c.last_sender == user.pk:
            c.preview = f"You: {c.preview}"
        c.pinned = c.pinned_at is not None
        c.muted = bool(c.muted_until and c.muted_until > timezone.now())
    return items


def conversations(user, q="", page=1):
    """One page of conversations and whether more follow."""
    page = max(1, page)
    rows = list(conversation_rows(user, q)[(page - 1) * CONV_PAGE: page * CONV_PAGE + 1])
    return describe(rows[:CONV_PAGE], user), len(rows) > CONV_PAGE


def _other(request, public_id):
    other = get_object_or_404(User.objects.select_related("profile"), public_id=public_id, is_active=True, profile__member_id__isnull=False)
    if other == request.user:
        raise Http404()
    return other


def _mark_read(conv, user):
    if conv:
        conv.messages.filter(read_at__isnull=True).exclude(sender=user).update(read_at=timezone.now())


def inbox(request):
    tab = request.GET.get("tab", "")
    if tab in ("classmates", "connections"):
        from .views_groups import groups_page

        groups, more = groups_page(request.user, tab)
        return render(request, "messages.html", {"groups": groups, "more": more, "tab": tab, "nav_key": "messages"})
    convs, more = conversations(request.user)
    return render(request, "messages.html", {"convs": convs, "more": more, "tab": "chats", "nav_key": "messages"})


def thread(request, public_id):
    me = request.user
    other = _other(request, public_id)
    conv = Conversation.find(me, other)
    allowed = can_message(me, other)
    if request.method == "POST":
        if not allowed:
            return JsonResponse({"ok": False, "error": f"You can message {other.first_name} once you are connected."}, status=403)
        return _send(request, other, conv)
    items, older, found, st = [], False, None, None
    if conv:
        _mark_read(conv, me)
        purge(conv)
        st = ConversationState.objects.filter(conversation=conv, user=me).first()
        at = request.GET.get("around", "")
        if at.isdigit() and visible(conv, me).filter(pk=int(at)).exists():
            # A search result opens in place with the messages around it.
            rows, older = around(conv, me, int(at))
            items = list(_with_quotes(Message.objects.filter(pk__in=[m.pk for m in rows]).order_by("pk")))
            found = int(at)
        else:
            rows = list(_with_quotes(visible(conv, me).order_by("-pk"))[:THREAD_PAGE + 1])
            older = len(rows) > THREAD_PAGE
            items = rows[:THREAD_PAGE][::-1]
        for m in items:
            m.day = timezone.localdate(m.created_at)
    if not allowed:
        other.profile.state = Connection.states(me, [other.pk]).get(other.pk, "none")
    quote = None
    if allowed and (request.GET.get("comment") or "").isdigit():
        quote = _shareable_comment(me, other, request.GET["comment"])
    convs, more = conversations(me)
    return render(request, "messages.html", {"convs": convs, "more": more, "tab": "chats", "older": older, "other": other, "items": items, "conv": conv, "nav_key": "messages", "today": timezone.localdate(),
                                              "allowed": allowed, "quote": quote, "now": timezone.now().isoformat(), "found": found,
                                              "status": presence.label(presence.status(me, other)), "pinned": bool(st and st.pinned_at),
                                              "muted": bool(st and st.muted),
                                              "last_id": items[-1].pk if items else 0})


def _with_quotes(qs):
    return qs.select_related("sender__profile", "conversation", "reply_to__sender", "comment__author", "comment__post").prefetch_related("reactions")


def _send(request, other, conv):
    msg, error = send_message(request.user, other, conv, request.POST, request.FILES.get("file"))
    if error:
        return JsonResponse({"ok": False, "error": error}, status=400)
    msg = _with_quotes(Message.objects.filter(pk=msg.pk)).get()
    html = render_to_string("message.html", {"m": msg, "me": request.user}, request)
    return JsonResponse({"ok": True, "html": html, "id": msg.pk})


def _email_new_message(sender, reader, msg):
    """Every message is followed by an email telling the reader a message is waiting."""
    profile = getattr(reader, "profile", None)
    if not reader.email or not wants(profile, "message", "email"):
        return
    preview = msg.preview() or "Sent a message"
    try:
        send_branded(reader.email, f"New message from {sender.get_full_name()}", "member_note", {
            "name": reader.first_name, "button": "Read and reply",
            "link": settings.SITE_URL + reverse("messaging:thread", args=[sender.public_id]),
            "lines": [f"{sender.get_full_name()} sent you a message on Alumni Connect.", preview],
        })
    except Exception:
        log.exception("Could not email a message notice to member %s", reader.pk)


@require_GET
def new(request, public_id):
    """Messages that arrived after the last one on screen. The thread asks every few seconds."""
    me = request.user
    other = _other(request, public_id)
    conv = Conversation.find(me, other)
    try:
        after = int(request.GET.get("after", 0))
    except ValueError:
        after = 0
    now = timezone.now().isoformat()
    if not conv:
        return JsonResponse({"html": "", "last": after, "seen": 0, "changed": [], "now": now, "status": "", "typing": False})
    items = list(_with_quotes(visible(conv, me).filter(pk__gt=after).exclude(sender=me)))
    _mark_read(conv, me)
    seen = conv.messages.filter(sender=me, read_at__isnull=False).order_by("-pk").values_list("pk", flat=True).first() or 0
    html = "".join(render_to_string("message.html", {"m": m, "me": me}, request) for m in items)
    changed = []
    since = parse_datetime(request.GET.get("since", "") or "")
    if since and timezone.is_aware(since):
        rows = _with_quotes(visible(conv, me).filter(updated_at__gt=since, pk__lte=after))[:50]
        changed = [{"id": m.pk, "html": render_to_string("message.html", {"m": m, "me": me}, request)} for m in rows]
    return JsonResponse({"html": html, "last": items[-1].pk if items else after, "seen": seen, "changed": changed, "now": now, "status": presence.label(presence.status(me, other)), "typing": presence.is_typing(conv, other)})


def _one(request, msg):
    msg = _with_quotes(Message.objects.filter(pk=msg.pk)).get()
    return render_to_string("message.html", {"m": msg, "me": request.user}, request)


@require_POST
def message_react(request, pk):
    msg = member_message(request.user, pk)
    if msg is None:
        raise Http404()
    error = react(request.user, msg, request.POST.get("kind", ""))
    if error:
        return JsonResponse({"ok": False, "error": error}, status=400)
    return JsonResponse({"ok": True, "html": _one(request, msg)})


@require_POST
def message_delete(request, pk):
    msg = member_message(request.user, pk)
    if msg is None:
        raise Http404()
    everyone = request.POST.get("for") == "everyone"
    error = delete_message(request.user, msg, everyone)
    if error:
        return JsonResponse({"ok": False, "error": error}, status=400)
    return JsonResponse({"ok": True, "html": _one(request, msg) if everyone else "", "removed": not everyone,
                         "message": "Message deleted for everyone." if everyone else "Message deleted for you."})


@require_POST
def message_undo(request, pk):
    msg, error = undo_delete(request.user, pk)
    if error:
        return JsonResponse({"ok": False, "error": error}, status=400)
    return JsonResponse({"ok": True, "html": _one(request, msg), "id": msg.pk})


@require_POST
def typing(request, public_id):
    conv = Conversation.find(request.user, _other(request, public_id))
    if conv:
        presence.set_typing(conv, request.user)
    return JsonResponse({"ok": True})


@require_POST
def pin_thread(request, public_id):
    conv = Conversation.find(request.user, _other(request, public_id))
    if conv is None:
        raise Http404()
    st, error = pin(conv, request.user, request.POST.get("pin") == "1")
    if error:
        return JsonResponse({"ok": False, "error": error}, status=400)
    return JsonResponse({"ok": True, "pinned": bool(st.pinned_at), "message": "Pinned to the top." if st.pinned_at else "Unpinned."})


@require_POST
def mute_thread(request, public_id):
    conv = Conversation.find(request.user, _other(request, public_id))
    if conv is None:
        raise Http404()
    length = request.POST.get("for", "off")
    st = mute(conv, request.user, length)
    words = {"8h": "Muted for 8 hours.", "week": "Muted for a week."}.get(length, "Notifications are on.")
    return JsonResponse({"ok": True, "muted": st.muted, "message": words})


def search_thread(request, public_id):
    """Messages in this conversation that contain the words typed."""
    other = _other(request, public_id)
    conv = Conversation.find(request.user, other)
    q = (request.GET.get("q") or "").strip()[:80]
    rows = search(conv, request.user, q) if conv else Message.objects.none()
    page = Paginator(rows, 20).get_page(request.GET.get("page"))
    return render(request, "chat_search.html", {"other": other, "q": q, "page": page, "items": page.object_list, "keep": keep(q=q), "nav_key": "messages"})


SHARED_TABS = [("media", "Photos"), ("docs", "Documents"), ("links", "Links")]


def thread_shared(request, public_id):
    """What the two people shared: photos, documents and links, newest first."""
    me = request.user
    other = _other(request, public_id)
    conv = Conversation.find(me, other)
    kind = request.GET.get("kind", "media")
    kind = kind if kind in dict(SHARED_TABS) else "media"
    q = " ".join((request.GET.get("q") or "").split())[:80] if kind != "media" else ""
    rows = _with_quotes(shared(conv, me, kind, q)) if conv else Message.objects.none()
    page = Paginator(rows, 30 if kind == "media" else 20).get_page(request.GET.get("page"))
    for m in page.object_list:
        m.found_links = links_in(m.body) if kind == "links" else []
    tabs = [(k, label, shared(conv, me, k).count() if conv else 0) for k, label in SHARED_TABS]
    return render(request, "chat_shared.html", {"other": other, "kind": kind, "tabs": tabs, "page": page, "items": page.object_list,
                                                "keep": urlencode({"kind": kind, **({"q": q} if q else {})}), "q": q, "nav_key": "messages",
                                                "reasons": REPORT_REASONS})


@require_GET
def conv_list(request):
    """The conversation list, searched and paged, for the live list on the messages page."""
    page = int(request.GET["page"]) if request.GET.get("page", "").isdigit() else 1
    tab = request.GET.get("tab", "")
    if tab in ("classmates", "connections"):
        from .views_groups import groups_page

        groups, more = groups_page(request.user, tab, request.GET.get("q", ""), page)
        html = render_to_string("group_list.html", {"groups": groups, "first": page == 1, "tab": tab, "active": request.GET.get("active", "")}, request)
        return JsonResponse({"html": html, "more": more, "page": max(1, page)})
    convs, more = conversations(request.user, request.GET.get("q", ""), page)
    html = render_to_string("conversation_list.html", {"convs": convs, "other": None, "first": page == 1,
                                                       "active": request.GET.get("active", "")}, request)
    return JsonResponse({"html": html, "more": more, "page": max(1, page)})


@require_GET
def older(request, public_id):
    """Earlier messages, loaded when the reader scrolls to the top of the thread."""
    me = request.user
    other = _other(request, public_id)
    conv = Conversation.find(me, other)
    before = request.GET.get("before", "")
    if not conv or not before.isdigit():
        return JsonResponse({"html": "", "more": False, "first": 0})
    rows = list(_with_quotes(conv.messages.filter(pk__lt=int(before)).order_by("-pk"))[:THREAD_PAGE + 1])
    items = rows[:THREAD_PAGE][::-1]
    for m in items:
        m.day = timezone.localdate(m.created_at)
    html = render_to_string("message_days.html", {"items": items, "today": timezone.localdate()}, request)
    return JsonResponse({"html": html, "more": len(rows) > THREAD_PAGE, "first": items[0].pk if items else 0})


@require_GET
def message_file(request, pk):
    msg = member_message(request.user, pk)
    if msg is None or not msg.file or msg.deleted_at:
        raise Http404()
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
        raise Http404()
    response = FileResponse(handle, content_type=msg.file_type or "application/octet-stream")
    response["Content-Length"] = str(os.path.getsize(msg.file.path))
    response["Content-Disposition"] = content_disposition_header(not (msg.is_image or msg.is_voice), msg.file_name or "file")
    response["Cache-Control"] = "private, max-age=86400"
    response.private_cache = True
    return response
