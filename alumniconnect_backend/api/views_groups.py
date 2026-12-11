from django.utils import timezone
from rest_framework.decorators import api_view, authentication_classes, parser_classes, permission_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny

from messaging import groups as svc
from messaging import presence
from messaging.models import GROUP_KINDS, GROUP_LIMITS, ConversationState, Message
from messaging.services import around, links_in, mark_read, mute, pin, purge, search, send_message, share_card, shared, visible
from messaging.views import conversations
from messaging.views_groups import SHARE_TO_MAX, share_to

from . import serial
from .base import fail, ok, page_of
from .views_messages import THREAD_PAGE, _quotes, _since


def _group(request, public_id):
    return svc.group_for(request.user, public_id)


def _header(request, g, size):
    """The group in the shape of a chat header, so the app's chat screen can show it."""
    photo = serial.group(g, size, request)["photo"]
    return {"id": str(g.public_id), "name": g.name, "first_name": g.name, "initials": g.initials, "photo": photo, "photo_full": photo,
            "class_label": f"{size} people", "headline": g.batch_label, "about": g.about, "city": "", "member_id": ""}


# ─────────────────────────────────────────────────────────────
# GROUP LISTS AND NEW GROUPS
# ─────────────────────────────────────────────────────────────
@api_view(["GET", "POST"])
def groups(request):
    """GET lists the member's groups (?kind=classmates|connections, ?q). POST {"name", "kind", "batch", "people": [ids]} makes one."""
    me = request.user
    if request.method == "POST":
        people = request.data.get("people") if isinstance(request.data.get("people"), list) else []
        grp, error = svc.create(me, request.data.get("name", ""), str(request.data.get("kind", "")), str(request.data.get("batch", "")), people)
        if error:
            return fail(error)
        return ok({"group": {**serial.group(grp, request=request), "link": invite_link(grp)}}, "Group created.", code=201)
    page, meta = page_of(request, svc.group_rows(me, request.query_params.get("kind", ""), request.query_params.get("q", "")))
    items = svc.describe_groups(page.object_list, me)
    return ok({"groups": [{**serial.group(g, g.size, request), "preview": g.preview, "unread": g.unread, "last_at": serial.stamp(g.last_at) if g.last_at else None,
                           "pinned": g.pinned, "muted": g.muted} for g in items],
               "batches": [{"key": b[0], "label": b[3]} for b in svc.batches_of(me)],
               "limits": GROUP_LIMITS, "kinds": [{"key": k, "label": label} for k, label in GROUP_KINDS], **meta})


@api_view(["GET"])
def group_people(request):
    """People who can be added. ?group=<id> for an existing group, or ?kind=&batch= for a new one. ?q searches names."""
    me, q = request.user, request.query_params.get("q", "")
    if request.query_params.get("group"):
        grp, _ = _group(request, request.query_params["group"])
        if grp is None:
            return fail("Not found.", 404)
        qs = svc.candidates(me, grp.kind, group=grp, q=q)
    else:
        kind = request.query_params.get("kind", "")
        args = {}
        if kind == "classmates":
            found = [b for b in svc.batches_of(me) if b[0] == request.query_params.get("batch", "")]
            if not found:
                return ok({"people": [], "has_more": False, "page": 1, "total": 0})
            args = {"level": found[0][0], "school_id": found[0][1].pk, "year": found[0][2]}
        qs = svc.candidates(me, "classmates" if kind == "classmates" else "connections", q=q, **args)
    page, meta = page_of(request, qs)
    return ok({"people": [serial.person(request, u) for u in page.object_list], **meta})


# ─────────────────────────────────────────────────────────────
# A GROUP CONVERSATION
# The replies match the private chat ones, so the same screen shows both.
# ─────────────────────────────────────────────────────────────
@api_view(["GET", "POST"])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def group_thread(request, public_id):
    me = request.user
    grp, member = _group(request, public_id)
    if grp is None:
        return fail("Not found.", 404)
    conv = grp.conversation
    if request.method == "POST":
        msg, error = send_message(me, None, conv, request.data, request.FILES.get("file"))
        if error:
            return fail(error)
        return ok({"message": serial.message(request, _quotes(Message.objects.filter(pk=msg.pk)).get(), me)}, code=201)
    mark_read(conv, me)
    purge(conv)
    st = ConversationState.objects.filter(conversation=conv, user=me).first()
    newer = False
    at = request.query_params.get("around", "")
    if at.isdigit():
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
    size = grp.members.count()
    return ok({"member": _header(request, grp, size), "group": {**serial.group(grp, size, request), "admin": member.admin}, "allowed": True, "has_more": more,
               "has_newer": newer, "now": serial.stamp(timezone.now()), "messages": [serial.message(request, m, me) for m in items],
               "online": False, "last_seen": None, "status": f"{size} people", "typing": False, "seen": svc.seen_upto(conv, me),
               "pinned": bool(st and st.pinned_at), "muted": bool(st and st.muted)})


@api_view(["GET"])
def group_new(request, public_id):
    me = request.user
    grp, _ = _group(request, public_id)
    if grp is None:
        return fail("Not found.", 404)
    conv = grp.conversation
    after = request.query_params.get("after", "")
    after = int(after) if after.isdigit() else 0
    items = list(_quotes(visible(conv, me).filter(pk__gt=after).exclude(sender=me)))
    mark_read(conv, me)
    changed = []
    since = _since(request.query_params.get("since"))
    if since:
        changed = list(_quotes(visible(conv, me).filter(updated_at__gt=since, pk__lte=after))[:50])
    names = svc.typing_names(conv, me)
    return ok({"messages": [serial.message(request, m, me) for m in items], "seen": svc.seen_upto(conv, me), "now": serial.stamp(timezone.now()),
               "changed": [serial.message(request, m, me) for m in changed], "online": False, "last_seen": None,
               "status": svc.typing_label(names) or f"{grp.members.count()} people", "typing": bool(names)})


@api_view(["POST"])
def group_typing(request, public_id):
    grp, _ = _group(request, public_id)
    if grp:
        presence.set_typing(grp.conversation, request.user)
    return ok({})


@api_view(["POST"])
def group_pin(request, public_id):
    grp, _ = _group(request, public_id)
    if grp is None:
        return fail("Not found.", 404)
    st, error = pin(grp.conversation, request.user, request.data.get("pin") in (True, "true", "1", 1))
    return fail(error) if error else ok({"pinned": bool(st.pinned_at)}, "Pinned." if st.pinned_at else "Unpinned.")


@api_view(["POST"])
def group_mute(request, public_id):
    grp, _ = _group(request, public_id)
    if grp is None:
        return fail("Not found.", 404)
    length = str(request.data.get("for", "off"))
    st = mute(grp.conversation, request.user, length)
    words = {"8h": "Muted for 8 hours.", "week": "Muted for a week."}.get(length, "Notifications are on.")
    return ok({"muted": st.muted, "until": serial.stamp(st.muted_until) if st.muted else None}, words)


@api_view(["GET"])
def group_search(request, public_id):
    me = request.user
    grp, _ = _group(request, public_id)
    if grp is None:
        return ok({"results": [], "has_more": False, "page": 1, "total": 0})
    page, meta = page_of(request, search(grp.conversation, me, request.query_params.get("q", "")), 20)
    return ok({"results": [{"id": m.pk, "mine": m.sender_id == me.pk, "body": m.body[:240], "created_at": serial.stamp(m.created_at)}
                           for m in page.object_list], **meta})


@api_view(["GET"])
def group_shared(request, public_id):
    me = request.user
    grp, _ = _group(request, public_id)
    kind = request.query_params.get("kind", "media")
    kind = kind if kind in ("media", "docs", "links") else "media"
    if grp is None:
        return ok({"items": [], "kind": kind, "has_more": False, "page": 1, "total": 0})
    page, meta = page_of(request, _quotes(shared(grp.conversation, me, kind, request.query_params.get("q", ""))), 30 if kind == "media" else 20)
    rows = []
    for m in page.object_list:
        row = {"id": m.pk, "mine": m.sender_id == me.pk, "created_at": serial.stamp(m.created_at)}
        if kind == "links":
            row.update({"links": links_in(m.body), "body": m.body})
        else:
            row["file"] = serial.message(request, m, me)["file"]
        rows.append(row)
    return ok({"items": rows, "kind": kind, **meta})


def invite_link(grp):
    from django.conf import settings
    from django.urls import reverse

    return settings.SITE_URL + reverse("messaging:join", args=[grp.invite_code])


@api_view(["GET", "POST"])
def group_join(request, code):
    """GET shows the group an invite link opens and whether the member can join. POST joins."""
    from messaging.models import ChatGroup

    me = request.user
    if request.method == "POST":
        grp, error = svc.join(me, code)
        if error:
            return fail(error, 404 if grp is None else 400)
        return ok({"group": serial.group(grp, request=request)}, f"You joined {grp.name}.")
    grp = ChatGroup.objects.select_related("school").filter(invite_code=str(code)[:20]).first()
    if grp is None:
        return fail("This invite link is no longer valid.", 404)
    inside = grp.members.filter(user=me).exists()
    data = serial.group(grp, request=request)
    if not inside:
        data["photo"] = ""
    return ok({"group": data, "member": inside, "reason": "" if inside else (svc.can_join(grp, me) or "")})


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def group_photo(request, public_id):
    """The group photo, through a signed link that runs out after a week."""
    from django.core import signing

    from messaging.models import ChatGroup
    from messaging.views_groups import photo_response

    grp = ChatGroup.objects.filter(public_id=public_id).first()
    try:
        name = signing.loads(request.query_params.get("t", ""), salt="group-photo", max_age=7 * 86400)
    except signing.BadSignature:
        name = None
    if grp is None or not grp.photo or name != grp.photo.name:
        return fail("Not found.", 404)
    return photo_response(grp, request.query_params.get("size"))


@api_view(["GET", "POST"])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def group_info(request, public_id):
    """GET: the group and its people, thirty a page. POST {"action": add|remove|admin|rename|leave, "people", "person", "name"}."""
    me = request.user
    grp, member = _group(request, public_id)
    if grp is None:
        return fail("Not found.", 404)
    if request.method == "POST":
        action = str(request.data.get("action", ""))
        if action == "add":
            people = request.data.get("people") if isinstance(request.data.get("people"), list) else []
            count, error = svc.add(grp, me, people)
            note = f"Added {count} {'person' if count == 1 else 'people'}."
        elif action == "remove":
            error, note = svc.remove(grp, me, str(request.data.get("person", ""))), "Removed from the group."
        elif action == "admin":
            error, note = svc.make_admin(grp, me, str(request.data.get("person", ""))), "Now a group admin."
        elif action == "rename":
            error, note = svc.rename(grp, me, request.data.get("name", "")), "Group renamed."
        elif action == "profile":
            remove = str(request.data.get("remove_photo", "")).lower() in ("1", "true")
            error = svc.update_profile(grp, me, request.data.get("name", grp.name), request.data.get("about", ""), request.FILES.get("photo"), remove)
            note = "Group saved."
        elif action == "link":
            error, note = svc.new_link(grp, me), "The old link no longer works. Share the new one."
        elif action == "leave":
            svc.leave(grp, me)
            return ok({"left": True}, f"You left {grp.name}.")
        else:
            return fail("Choose what to do.")
        if error:
            return fail(error)
        grp.refresh_from_db()
        return ok({"group": serial.group(grp, request=request)}, note)
    page, meta = page_of(request, svc.people(grp, request.query_params.get("q", "")), 10)
    return ok({"group": {**serial.group(grp, request=request), "admin": member.admin, "link": invite_link(grp)},
               "people": [{**serial.person(request, gm.user), "admin": gm.admin, "me": gm.user_id == me.pk} for gm in page.object_list], **meta})


# ─────────────────────────────────────────────────────────────
# SHARING INTO CHATS AND GROUPS
# ─────────────────────────────────────────────────────────────
@api_view(["GET", "POST"])
def share(request):
    """GET ?kind=&id= lists recent chats and groups to send to. POST {"kind", "id", "to": ["p:<id>", "g:<id>"], "note"} sends."""
    me = request.user
    src = request.data if request.method == "POST" else request.query_params
    kind, pk = str(src.get("kind", "")), str(src.get("id", ""))
    card = share_card(me, kind, pk)
    if card is None:
        return fail("This can no longer be shared.", 404)
    if request.method == "POST":
        to = request.data.get("to") if isinstance(request.data.get("to"), list) else []
        sent, error = share_to(me, kind, pk, to, request.data.get("note", ""))
        if error:
            return fail(error)
        return ok({"sent": sent}, f"Sent to {sent} {'chat' if sent == 1 else 'chats'}.")
    convs, _ = conversations(me)
    grps = svc.describe_groups(svc.group_rows(me)[:20], me)
    targets = [{"to": f"p:{c.person.public_id}", "name": c.person.get_full_name(), "initials": c.person.initials,
                "photo": serial.photo(request, c.person.profile), "line": "Chat"} for c in convs]
    targets += [{"to": f"g:{g.public_id}", "name": g.name, "initials": g.initials, "photo": "",
                 "line": f"{g.get_kind_display()} group"} for g in grps]
    return ok({"card": {"kind": card["kind"], "title": card["title"], "line": card["line"], "link": serial.url(request, card["path"])},
               "targets": targets, "max": SHARE_TO_MAX})
