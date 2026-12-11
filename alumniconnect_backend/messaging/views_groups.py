from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_GET, require_POST

from alumniconnect.queries import keep

from . import groups as svc
from . import presence
from .models import GROUP_KINDS, GROUP_LIMITS, Conversation, ConversationState, Message
from .services import mark_read, mute, pin, purge, send_message, share_card, visible

THREAD_PAGE = 40


def groups_page(user, kind, q="", page=1):
    page = max(1, page)
    rows = list(svc.group_rows(user, kind, q)[(page - 1) * svc.GROUP_PAGE: page * svc.GROUP_PAGE + 1])
    return svc.describe_groups(rows[:svc.GROUP_PAGE], user), len(rows) > svc.GROUP_PAGE


def _group(request, public_id):
    group, member = svc.group_for(request.user, public_id)
    if group is None:
        raise Http404()
    return group, member


def _with_quotes(qs):
    return qs.select_related("sender__profile", "conversation", "reply_to__sender", "comment__author", "comment__post").prefetch_related("reactions")


def _render(request, m):
    return render_to_string("message.html", {"m": m, "me": request.user}, request)


def group(request, public_id):
    me = request.user
    grp, member = _group(request, public_id)
    conv = grp.conversation
    if request.method == "POST":
        msg, error = send_message(me, None, conv, request.POST, request.FILES.get("file"))
        if error:
            return JsonResponse({"ok": False, "error": error}, status=400)
        msg = _with_quotes(Message.objects.filter(pk=msg.pk)).get()
        return JsonResponse({"ok": True, "html": _render(request, msg), "id": msg.pk})
    mark_read(conv, me)
    purge(conv)
    st = ConversationState.objects.filter(conversation=conv, user=me).first()
    rows = list(_with_quotes(visible(conv, me).order_by("-pk"))[:THREAD_PAGE + 1])
    older = len(rows) > THREAD_PAGE
    items = rows[:THREAD_PAGE][::-1]
    for m in items:
        m.day = timezone.localdate(m.created_at)
    tab = grp.kind
    groups, more = groups_page(me, tab)
    return render(request, "group_thread.html", {
        "group": grp, "member": member, "conv": conv, "items": items, "older": older, "groups": groups, "more": more, "tab": tab,
        "size": grp.members.count(), "today": timezone.localdate(), "now": timezone.now().isoformat(), "nav_key": "messages",
        "pinned": bool(st and st.pinned_at), "muted": bool(st and st.muted), "last_id": items[-1].pk if items else 0})


@require_GET
def group_new(request, public_id):
    me = request.user
    grp, _ = _group(request, public_id)
    conv = grp.conversation
    try:
        after = int(request.GET.get("after", 0))
    except ValueError:
        after = 0
    items = list(_with_quotes(visible(conv, me).filter(pk__gt=after).exclude(sender=me)))
    mark_read(conv, me)
    changed = []
    since = parse_datetime(request.GET.get("since", "") or "")
    if since and timezone.is_aware(since):
        changed = [{"id": m.pk, "html": _render(request, m)} for m in _with_quotes(visible(conv, me).filter(updated_at__gt=since, pk__lte=after))[:50]]
    typing = svc.typing_label(svc.typing_names(conv, me))
    return JsonResponse({"html": "".join(_render(request, m) for m in items), "last": items[-1].pk if items else after, "seen": svc.seen_upto(conv, me),
                         "changed": changed, "now": timezone.now().isoformat(), "status": "", "typing": typing or False})


@require_GET
def group_older(request, public_id):
    me = request.user
    grp, _ = _group(request, public_id)
    before = request.GET.get("before", "")
    if not before.isdigit():
        return JsonResponse({"html": "", "more": False, "first": 0})
    rows = list(_with_quotes(visible(grp.conversation, me).filter(pk__lt=int(before)).order_by("-pk"))[:THREAD_PAGE + 1])
    items = rows[:THREAD_PAGE][::-1]
    for m in items:
        m.day = timezone.localdate(m.created_at)
    html = render_to_string("message_days.html", {"items": items, "today": timezone.localdate()}, request)
    return JsonResponse({"html": html, "more": len(rows) > THREAD_PAGE, "first": items[0].pk if items else 0})


@require_POST
def group_typing(request, public_id):
    grp, _ = _group(request, public_id)
    presence.set_typing(grp.conversation, request.user)
    return JsonResponse({"ok": True})


@require_POST
def group_pin(request, public_id):
    grp, _ = _group(request, public_id)
    st, error = pin(grp.conversation, request.user, request.POST.get("pin") == "1")
    if error:
        return JsonResponse({"ok": False, "error": error}, status=400)
    return JsonResponse({"ok": True, "pinned": bool(st.pinned_at), "message": "Pinned to the top." if st.pinned_at else "Unpinned."})


@require_POST
def group_mute(request, public_id):
    grp, _ = _group(request, public_id)
    length = request.POST.get("for", "off")
    st = mute(grp.conversation, request.user, length)
    words = {"8h": "Muted for 8 hours.", "week": "Muted for a week."}.get(length, "Notifications are on.")
    return JsonResponse({"ok": True, "muted": st.muted, "message": words})


def group_info(request, public_id):
    """Members of the group. Admins add, remove and rename here; anyone can leave."""
    me = request.user
    grp, member = _group(request, public_id)
    if request.method == "POST":
        action = request.POST.get("action", "")
        error, note = None, ""
        if action == "add":
            count, error = svc.add(grp, me, request.POST.getlist("people"))
            note = f"Added {count} {'person' if count == 1 else 'people'}."
        elif action == "remove":
            error, note = svc.remove(grp, me, request.POST.get("person", "")), "Removed from the group."
        elif action == "admin":
            error, note = svc.make_admin(grp, me, request.POST.get("person", "")), "Now a group admin."
        elif action == "rename":
            error, note = svc.rename(grp, me, request.POST.get("name", "")), "Group renamed."
        elif action == "profile":
            error = svc.update_profile(grp, me, request.POST.get("name", ""), request.POST.get("about", ""), request.FILES.get("photo"),
                                       request.POST.get("remove_photo") == "1")
            note = "Group saved."
        elif action == "link":
            error, note = svc.new_link(grp, me), "The old link no longer works. Share the new one."
        elif action == "leave":
            svc.leave(grp, me)
            messages.success(request, f"You left {grp.name}.")
            return redirect(f"{_inbox()}?tab={grp.kind}")
        if error:
            messages.error(request, error)
        elif note:
            messages.success(request, note)
        return redirect("messaging:group_info", public_id=grp.public_id)
    q = (request.GET.get("q") or "").strip()[:60]
    people = Paginator(svc.people(grp, q), 10).get_page(request.GET.get("page"))
    size = grp.members.count()
    link = request.build_absolute_uri(reverse("messaging:join", args=[grp.invite_code]))
    return render(request, "group_info.html", {"group": grp, "member": member, "people": people, "size": size, "nav_key": "messages",
                                               "room": max(0, grp.limit - size), "q": q, "keep": keep(q=q), "link": link,
                                               "created": request.GET.get("created") == "1"})


def photo_response(grp, size):
    """The group photo, as a small copy when asked, for members only (callers check)."""
    from alumniconnect import thumbs

    name = thumbs.thumbnail(grp.photo, thumbs.size_for(size)) if size else grp.photo.name
    try:
        handle = grp.photo.storage.open(name, "rb")
    except (FileNotFoundError, OSError):
        raise Http404()
    response = FileResponse(handle, content_type="image/jpeg")
    response["Cache-Control"] = "private, max-age=604800"
    return response


@require_GET
def group_photo(request, public_id):
    grp, _ = _group(request, public_id)
    if not grp.photo:
        raise Http404()
    return photo_response(grp, request.GET.get("size"))


def join(request, code):
    """Where an invite link opens: the group and a button to join, or why the member cannot."""
    from .models import ChatGroup

    grp = ChatGroup.objects.select_related("school").filter(invite_code=str(code)[:20]).first()
    if grp is None:
        return render(request, "group_join.html", {"group": None, "nav_key": "messages"}, status=404)
    if grp.members.filter(user=request.user).exists():
        return redirect("messaging:group", public_id=grp.public_id)
    if request.method == "POST":
        _, error = svc.join(request.user, code)
        if not error:
            messages.success(request, f"You joined {grp.name}.")
            return redirect("messaging:group", public_id=grp.public_id)
        messages.error(request, error)
    return render(request, "group_join.html", {"group": grp, "size": grp.members.count(), "reason": svc.can_join(grp, request.user), "nav_key": "messages"})


def _inbox():
    return reverse("messaging:inbox")


@require_GET
def group_people(request):
    """People who can be added, as checkbox rows, twenty a page. ?group=<id> or ?kind=&batch= for a new group."""
    me = request.user
    q = request.GET.get("q", "")
    page = request.GET.get("page", "1")
    grp = None
    if request.GET.get("group"):
        grp, _ = svc.group_for(me, request.GET["group"])
        if grp is None:
            raise Http404()
        qs = svc.candidates(me, grp.kind, group=grp, q=q)
    else:
        kind = request.GET.get("kind", "")
        args = {}
        if kind == "classmates":
            found = [b for b in svc.batches_of(me) if b[0] == request.GET.get("batch", "")]
            if not found:
                return JsonResponse({"html": "", "more": False, "page": 1})
            args = {"level": found[0][0], "school_id": found[0][1].pk, "year": found[0][2]}
        qs = svc.candidates(me, "classmates" if kind == "classmates" else "connections", q=q, **args)
    pg = Paginator(qs, 20).get_page(page)
    html = render_to_string("group_people.html", {"people": pg.object_list, "first": pg.number == 1}, request)
    return JsonResponse({"html": html, "more": pg.has_next(), "page": pg.number})


def group_create(request):
    me = request.user
    kind = request.POST.get("kind") or request.GET.get("kind", "connections")
    kind = kind if kind in dict(GROUP_KINDS) else "connections"
    batches = svc.batches_of(me)
    if request.method == "POST":
        grp, error = svc.create(me, request.POST.get("name", ""), kind, request.POST.get("batch", ""), request.POST.getlist("people"))
        if error:
            messages.error(request, error)
        else:
            messages.success(request, f"{grp.name} is ready. Share the invite link so people can join.")
            return redirect(reverse("messaging:group_info", args=[grp.public_id]) + "?created=1#invite")
    return render(request, "group_create.html", {"kind": kind, "batches": batches, "limit": GROUP_LIMITS[kind], "nav_key": "messages",
                                                 "name": request.POST.get("name", ""), "batch": request.POST.get("batch", batches[0][0] if batches else "")})


# ─────────────────────────────────────────────────────────────
# SHARE A POST, JOB OR MENTOR INTO CHATS AND GROUPS
# ─────────────────────────────────────────────────────────────
SHARE_TO_MAX = 5


def share(request):
    """Picks up to five chats or groups and sends the item there, with an optional note."""
    me = request.user
    kind, pk = request.GET.get("kind") or request.POST.get("kind", ""), request.GET.get("id") or request.POST.get("id", "")
    card = share_card(me, kind, pk)
    if card is None:
        raise Http404()
    card["label"] = {"post": "Post", "job": "Job", "mentor": "Mentor"}[card["kind"]]
    if request.method == "POST":
        sent, error = share_to(me, kind, pk, request.POST.getlist("to"), request.POST.get("note", ""))
        if error:
            return JsonResponse({"ok": False, "error": error}, status=400)
        return JsonResponse({"ok": True, "message": f"Sent to {sent} {'chat' if sent == 1 else 'chats'}."})
    from .views import conversations

    convs, _ = conversations(me)
    groups = svc.describe_groups(svc.group_rows(me)[:20], me)
    return render(request, "share_pick.html", {"card": card, "kind": kind, "pk": pk, "convs": convs, "groups": groups,
                                               "max": SHARE_TO_MAX, "nav_key": "messages"})


def share_to(me, kind, pk, targets, note):
    """Sends a shared item to chats ("p:<public_id>") and groups ("g:<public_id>"). Returns (count, error)."""
    from accounts.models import User

    from .models import can_message

    targets = list(dict.fromkeys(str(t) for t in targets))[:SHARE_TO_MAX]
    if not targets:
        return 0, "Choose where to send it."
    data = {"body": str(note or "").strip()[:2000], "share_kind": kind, "share_id": pk}
    sent = 0
    for target in targets:
        prefix, _, key = target.partition(":")
        try:
            if prefix == "g":
                grp, _ = svc.group_for(me, key)
                if grp is None:
                    continue
                _, error = send_message(me, None, grp.conversation, data, None)
            elif prefix == "p":
                other = User.objects.filter(public_id=key, is_active=True).first()
                if other is None or not can_message(me, other):
                    continue
                _, error = send_message(me, other, Conversation.find(me, other), data, None)
            else:
                continue
        except (ValueError, ValidationError):
            continue
        if error:
            return sent, error
        sent += 1
    if not sent:
        return 0, "It could not be sent to the chats you chose."
    return sent, None
