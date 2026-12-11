import re
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from alumniconnect import thumbs
from alumniconnect.ratelimit import over_limit
from feed.models import Comment, Post
from feed.uploads import UploadError

from .models import REACTIONS, Conversation, Message, Reaction
from .uploads import check


def send_note(sender, recipient, body):
    """Puts a message from one member to another, as if the sender wrote it, so replies can follow.
    The caller sends its own email, so this one is marked as already emailed."""
    if sender is None or recipient is None or sender.pk == recipient.pk or not body:
        return None
    conv = Conversation.start(sender, recipient)
    msg = Message.objects.create(conversation=conv, sender=sender, body=body[:2000], emailed=True)
    Conversation.objects.filter(pk=conv.pk).update(last_at=msg.created_at)
    return msg


def shareable_comment(me, other, pk):
    """A comment both people can see, so it can be quoted in their conversation."""
    comment = Comment.objects.select_related("author", "post").filter(pk=pk).first()
    if comment is None:
        return None
    for person in (p for p in (me, other) if p is not None):
        if not Post.visible_to(person).filter(pk=comment.post_id, status="published").exists():
            return None
    return comment


def send_message(me, other, conv, data, upload):
    """
    Sends text, a photo, a document or a voice note, optionally as a reply to
    one message or with a shared comment. Used by the portal and the apps.
    Returns (message, error).
    """
    from .views import _email_new_message

    body = str(data.get("body", "") or "").strip()[:2000]
    voice = str(data.get("voice", "")) in ("1", "true", "True")
    comment = None
    if str(data.get("comment", "") or "").isdigit():
        comment = shareable_comment(me, other, data["comment"])
    if not body and not upload and not comment and not data.get("share_kind"):
        return None, "Write a message first."
    if over_limit(f"msg:{me.pk}", 120, 3600):
        return None, "You have sent many messages in the last hour. Please wait a little."
    if conv is None and over_limit(f"newconv:{me.pk}", 20, 86400):
        return None, "You have started many new conversations today. Please try again tomorrow."
    try:
        seconds = max(0, min(int(data.get("seconds") or 0), 32000)) if voice else None
    except (TypeError, ValueError):
        seconds = None
    checked = None
    if upload:
        try:
            checked = check(upload, voice=voice, seconds=seconds)
        except UploadError as exc:
            return None, str(exc)
    conv = conv or Conversation.start(me, other)
    share = share_target(me, data.get("share_kind"), data.get("share_id"))
    if not body and not upload and not comment and not share:
        return None, "Write a message first."
    reply_to = None
    if str(data.get("reply_to", "") or "").isdigit():
        reply_to = conv.messages.filter(pk=data["reply_to"]).first()
    msg = Message(conversation=conv, sender=me, body=body, reply_to=reply_to, comment=comment)
    if share:
        msg.share_kind, msg.share_id = share
    if checked:
        msg.file_name, msg.file_type = checked["name"], checked["content_type"]
        msg.file_size = getattr(upload, "size", None)
        if checked["kind"] == "voice":
            msg.seconds = seconds
            msg.file_name = "Voice note"
        msg.file.save(f"{timezone.now():%Y%m%d%H%M%S}-{checked['name']}", checked["content"], save=False)
    msg.emailed = True
    msg.save()
    Conversation.objects.filter(pk=conv.pk).update(last_at=msg.created_at)
    if conv.group_id:
        st = state_of(conv, me)
        st.read_upto = msg.pk
        st.save(update_fields=["read_upto"])
    elif other is not None:
        _email_new_message(me, other, msg)
    _push_message(conv, me, other, msg)
    return msg, None


def _push_message(conv, me, other, msg):
    """A push to the phones of everyone else in the chat who has not muted it or turned message pushes off."""
    from accounts.models import User
    from notifications.prefs import wants
    from notifications.push import enabled, push_message

    if not enabled():
        return
    if conv.group_id:
        people = User.objects.filter(chat_groups__group_id=conv.group_id).exclude(pk=me.pk).select_related("profile")
    else:
        people = [other] if other is not None else []
    silent = muted_ids_for(conv, people)
    readers = [u for u in people if u.pk not in silent and wants(getattr(u, "profile", None), "message", "push")]
    if readers:
        push_message(msg, readers)


def muted_ids_for(conv, people):
    from .models import ConversationState

    ids = [u.pk for u in people]
    return set(ConversationState.objects.filter(conversation=conv, user_id__in=ids, muted_until__gt=timezone.now()).values_list("user_id", flat=True))


def mark_read(conv, user):
    if not conv:
        return
    if conv.group_id:
        last = conv.messages.order_by("-pk").values_list("pk", flat=True).first() or 0
        st = state_of(conv, user)
        if last > st.read_upto:
            st.read_upto = last
            st.save(update_fields=["read_upto"])
        return
    conv.messages.filter(read_at__isnull=True).exclude(sender=user).update(read_at=timezone.now())


def unread_total(user):
    from .models import unread_count

    return unread_count(user)


# ─────────────────────────────────────────────────────────────
# SHARING POSTS, JOBS AND MENTORS INTO A CHAT
# A shared item is looked up again each time it shows, so a post that
# becomes private or a job that closes stops showing its details.
# ─────────────────────────────────────────────────────────────
SHARE_KINDS = ("post", "job", "mentor")


def share_target(me, kind, pk):
    """(kind, id) of something the sender can see and share, or None."""
    kind, pk = str(kind or ""), str(pk or "")[:40]
    if kind not in SHARE_KINDS or not pk:
        return None
    return (kind, pk) if share_card(me, kind, pk) else None


def share_card(viewer, kind, pk):
    """{"kind", "title", "line", "path", "photo"} for a shared item the viewer can see, or None."""
    from django.urls import reverse

    try:
        if kind == "post":
            from feed.mentions import plain

            post = Post.visible_to(viewer).filter(pk=pk, status="published").select_related("author").first()
            if post is None:
                return None
            text = plain(post.body or "")
            return {"kind": "post", "id": str(post.pk), "title": post.author.get_full_name(), "line": text[:160] + ("..." if len(text) > 160 else ""),
                    "path": reverse("feed:detail", args=[post.pk])}
        if kind == "job":
            from jobs.models import Job

            job = Job.objects.filter(pk=int(pk), status="open").first() if pk.isdigit() else None
            if job is None:
                return None
            return {"kind": "job", "id": str(job.pk), "title": job.title, "line": ", ".join(v for v in (job.workplace, job.location) if v),
                    "path": reverse("portal:job", args=[job.pk])}
        if kind == "mentor":
            from mentoring.models import MentorOffer

            offer = MentorOffer.objects.select_related("mentor").filter(mentor__public_id=pk, mentor__is_active=True, is_open=True).first()
            if offer is None:
                return None
            return {"kind": "mentor", "id": str(offer.mentor.public_id), "title": offer.mentor.get_full_name(), "line": offer.topics[:160],
                    "path": reverse("portal:member", args=[offer.mentor.public_id])}
    except (ValueError, TypeError, ValidationError):
        return None
    return None


# ─────────────────────────────────────────────────────────────
# REACTIONS, DELETING AND WHAT WAS SHARED
# The portal and the apps use these, so both behave the same way.
# ─────────────────────────────────────────────────────────────
DELETE_FOR_ALL_HOURS = 48
UNDO_SECONDS = 120
LINK = r"(https?://|www\.)"


def visible(conv, user):
    """The messages one person sees: everything except what they deleted for themselves."""
    return conv.messages.exclude(hidden_for=user)


def member_message(user, pk):
    """A message from one of the person's own conversations, or None."""
    return (Message.objects.select_related("conversation").filter(pk=pk)
            .filter(Q(conversation__user_a=user) | Q(conversation__user_b=user) | Q(conversation__group__members__user=user))
            .exclude(hidden_for=user).first())


def touch(msg):
    Message.objects.filter(pk=msg.pk).update(updated_at=timezone.now())


def react(user, msg, kind):
    """Adds a reaction, changes it, or takes it off when the same one is picked again."""
    if kind not in dict(REACTIONS) or msg.deleted_at:
        return "Choose a reaction."
    current = Reaction.objects.filter(message=msg, user=user).first()
    if current and current.kind == kind:
        current.delete()
    elif current:
        current.kind = kind
        current.save(update_fields=["kind"])
    else:
        Reaction.objects.create(message=msg, user=user, kind=kind)
    touch(msg)
    return None


def delete_message(user, msg, everyone):
    """Deletes for the person only, or for both people when the sender asks within two days."""
    if everyone:
        if msg.sender_id != user.pk:
            return "You can only delete your own messages for everyone."
        if msg.deleted_at:
            return None
        if timezone.now() - msg.created_at > timedelta(hours=DELETE_FOR_ALL_HOURS):
            return "Messages older than two days can only be deleted for you."
        msg.deleted_at = timezone.now()
        msg.save(update_fields=["deleted_at", "updated_at"])
    else:
        msg.hidden_for.add(user)
    purge(msg.conversation)
    return None


def undo_delete(user, msg_id):
    """Brings a message back within two minutes of deleting it."""
    since = timezone.now() - timedelta(seconds=UNDO_SECONDS)
    msg = (Message.objects.select_related("conversation").filter(pk=msg_id)
           .filter(Q(conversation__user_a=user) | Q(conversation__user_b=user) | Q(conversation__group__members__user=user)).first())
    if msg is None:
        return None, "That message is no longer there."
    if msg.deleted_at and msg.sender_id == user.pk:
        if msg.deleted_at < since or (not msg.body and not msg.file and not msg.comment_id):
            return None, "It is too late to undo that."
        msg.deleted_at = None
        msg.save(update_fields=["deleted_at", "updated_at"])
        return msg, None
    if msg.hidden_for.filter(pk=user.pk).exists():
        msg.hidden_for.remove(user)
        touch(msg)
        return msg, None
    return None, "It is too late to undo that."


def purge(conv):
    """Once the undo time has passed, a message deleted for everyone keeps no words, file or reactions."""
    since = timezone.now() - timedelta(seconds=UNDO_SECONDS)
    for msg in conv.messages.filter(deleted_at__lt=since).filter(~Q(body="") | ~Q(file="") | Q(comment__isnull=False)):
        if msg.file:
            thumbs.remove(msg.file)
            msg.file.delete(save=False)
        msg.reactions.all().delete()
        Message.objects.filter(pk=msg.pk).update(body="", file="", file_name="", file_type="", file_size=None, seconds=None, comment=None, reply_to=None)


def shared(conv, user, kind, q=""):
    """Photos, documents or links shared in a conversation, newest first. q finds documents by name and links by their text."""
    qs = visible(conv, user).filter(deleted_at__isnull=True)
    q = " ".join(str(q or "").split())[:80]
    if kind == "docs":
        qs = qs.exclude(file="").exclude(file_type__startswith="image/").exclude(file_type__startswith="audio/")
        return (qs.filter(file_name__icontains=q) if q else qs).order_by("-pk")
    if kind == "links":
        qs = qs.filter(body__iregex=LINK)
        return (qs.filter(body__icontains=q) if q else qs).order_by("-pk")
    return qs.exclude(file="").filter(file_type__startswith="image/").order_by("-pk")


def links_in(text):
    found = re.findall(r"(?:https?://|www\.)[^\s<>\"]+", text or "")
    return [u.rstrip(".,;:!?)") for u in found][:5]


def reaction_summary(msg, viewer_id):
    """[{kind, count, mine}] in the order of REACTIONS, from prefetched reactions."""
    counts, mine = {}, None
    for r in msg.reactions.all():
        counts[r.kind] = counts.get(r.kind, 0) + 1
        if r.user_id == viewer_id:
            mine = r.kind
    return [{"kind": k, "count": counts[k], "mine": mine == k} for k, _ in REACTIONS if k in counts]


# ─────────────────────────────────────────────────────────────
# PIN, MUTE AND SEARCH IN A CONVERSATION
# ─────────────────────────────────────────────────────────────
MAX_PINNED = 3
MUTE_FOR = {"8h": timedelta(hours=8), "week": timedelta(days=7)}


def state_of(conv, user):
    from .models import ConversationState

    return ConversationState.objects.get_or_create(conversation=conv, user=user)[0]


def pin(conv, user, on):
    """Pins a conversation to the top of the inbox. At most three."""
    from .models import ConversationState

    st = state_of(conv, user)
    if on and not st.pinned_at:
        if ConversationState.objects.filter(user=user, pinned_at__isnull=False).count() >= MAX_PINNED:
            return st, f"You can pin up to {MAX_PINNED} conversations. Unpin one first."
        st.pinned_at = timezone.now()
    elif not on:
        st.pinned_at = None
    st.save(update_fields=["pinned_at"])
    return st, ""


def mute(conv, user, length):
    """Stops notifications from this conversation for 8 hours or a week, or turns them back on."""
    st = state_of(conv, user)
    st.muted_until = timezone.now() + MUTE_FOR[length] if length in MUTE_FOR else None
    st.save(update_fields=["muted_until"])
    return st


def muted_ids(user):
    """Conversations this member muted right now."""
    from .models import ConversationState

    return set(ConversationState.objects.filter(user=user, muted_until__gt=timezone.now()).values_list("conversation_id", flat=True))


def search(conv, user, q):
    """Messages in this conversation that contain every word typed, newest first."""
    qs = visible(conv, user).filter(deleted_at__isnull=True).exclude(body="")
    words = (q or "").strip()[:80].split()[:5]
    if not words:
        return qs.none()
    for word in words:
        qs = qs.filter(body__icontains=word)
    return qs.select_related("sender").order_by("-pk")


def around(conv, user, pk, size=20):
    """Messages before and after one message, to open a search result in place."""
    qs = visible(conv, user)
    before = list(qs.filter(pk__lte=pk).order_by("-pk")[:size + 1])
    after = list(qs.filter(pk__gt=pk).order_by("pk")[:size])
    older = len(before) > size
    return list(reversed(before[:size])) + after, older
