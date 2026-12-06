"""
Chat groups. Classmates groups belong to one batch and anyone in that
batch can be added, up to 50 people. Connections groups are kept small,
up to 20, and an admin can only add people they are connected to.
"""
from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, F, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.models import User
from alumniconnect.ratelimit import over_limit
from network.models import Block, Connection

from .models import GROUP_KINDS, GROUP_LIMITS, LEVELS, ChatGroup, Conversation, ConversationState, GroupMember, Message

GROUP_PAGE = 20


def batches_of(user):
    """[(level, school, year, label)] for the batches the member belongs to."""
    p = user.profile
    rows = []
    for level, label in LEVELS:
        school, year = getattr(p, f"{level}_school"), getattr(p, f"{level}_year")
        if school and year:
            rows.append((level, school, year, f"{school.name}, {label} {year}"))
    if not p.olevel_school_id and p.alevel_school_id and p.alevel_year:
        # A-level only: they also belong with the Form 4 / Year 10 class two years ahead of them.
        year = p.alevel_year - A_LEVEL_AFTER
        rows.insert(0, ("olevel", p.alevel_school, year, f"{p.alevel_school.name}, {dict(LEVELS)['olevel']} {year}"))
    return rows


A_LEVEL_AFTER = 2  # A-level ends two years after Form 4 / Year 10


def batch_q(level, school_id, year, prefix="profile__"):
    """
    People in one class. Someone who did only A-level at the school counts
    with the Form 4 / Year 10 class that finished two years before them.
    """
    q = Q(**{f"{prefix}{level}_school_id": school_id, f"{prefix}{level}_year": year})
    if level == "olevel":
        q |= Q(**{f"{prefix}olevel_school__isnull": True, f"{prefix}alevel_school_id": school_id, f"{prefix}alevel_year": year + A_LEVEL_AFTER})
    return q


def members_q():
    return Q(is_active=True, profile__member_id__isnull=False, profile__approved_at__isnull=False)


def candidates(user, kind, level="", school_id=None, year=None, group=None, q=""):
    """People the member may add: their batch for a classmates group, their connections otherwise."""
    qs = User.objects.filter(members_q()).exclude(pk=user.pk).select_related("profile")
    if kind == "classmates":
        if group is not None:
            level, school_id, year = group.level, group.school_id, group.year
        if not (level and school_id and year):
            return qs.none()
        qs = qs.filter(batch_q(level, school_id, year))
    else:
        ids = Connection.objects.filter(status="accepted").filter(Q(from_user=user) | Q(to_user=user)).values_list("from_user_id", "to_user_id")
        friends = {a if b == user.pk else b for a, b in ids}
        qs = qs.filter(pk__in=friends)
    blocked = Block.objects.filter(Q(blocker=user) | Q(blocked=user)).values_list("blocker_id", "blocked_id")
    qs = qs.exclude(pk__in={x for pair in blocked for x in pair} - {user.pk})
    if group is not None:
        qs = qs.exclude(chat_groups__group=group)
    for word in (q or "").strip()[:60].split()[:3]:
        qs = qs.filter(Q(first_name__icontains=word) | Q(last_name__icontains=word))
    return qs.order_by("first_name", "last_name")


def membership(group, user):
    return GroupMember.objects.filter(group=group, user=user).first() if user else None


def group_for(user, public_id):
    """(group, membership) when the member belongs to the group, else (None, None)."""
    group = ChatGroup.objects.select_related("school", "conversation").filter(public_id=public_id).first()
    if group is None:
        return None, None
    member = membership(group, user)
    return (group, member) if member else (None, None)


def _check_people(user, kind, group_args, ids):
    """The users behind ids who may join, or an error."""
    ids = [str(i) for i in (ids or []) if str(i).strip()][:GROUP_LIMITS.get(kind, 20)]
    if not ids:
        return [], None
    allowed = candidates(user, kind, **group_args).filter(public_id__in=ids)
    people = list(allowed)
    if len(people) != len(set(ids)):
        return None, "Some of the people you chose cannot be added to this group."
    return people, None


def create(user, name, kind, batch, ids):
    """Creates a group with the member as its admin. Returns (group, error)."""
    name = " ".join(str(name or "").split())[:60]
    if not name:
        return None, "Give the group a name."
    if kind not in dict(GROUP_KINDS):
        return None, "Choose the kind of group."
    if over_limit(f"newgroup:{user.pk}", 10, 86400):
        return None, "You have made many groups today. Please try again tomorrow."
    args = {}
    if kind == "classmates":
        found = [b for b in batches_of(user) if b[0] == batch]
        if not found:
            return None, "Choose one of your classes."
        level, school, year, _ = found[0]
        args = {"level": level, "school_id": school.pk, "year": year}
    people, error = _check_people(user, kind, args, ids)
    if error:
        return None, error
    if len(people) + 1 > GROUP_LIMITS[kind]:
        return None, f"A {dict(GROUP_KINDS)[kind].lower()} group can have up to {GROUP_LIMITS[kind]} people."
    with transaction.atomic():
        group = ChatGroup.objects.create(name=name, kind=kind, level=args.get("level", ""), school_id=args.get("school_id"),
                                         year=args.get("year"), created_by=user)
        Conversation.objects.create(group=group, last_at=timezone.now())
        GroupMember.objects.create(group=group, user=user, admin=True, added_by=user)
        GroupMember.objects.bulk_create([GroupMember(group=group, user=p, added_by=user) for p in people])
    note_added(group, user, people)
    return group, None


def add(group, by, ids):
    """Adds people. Only admins can add. Returns (count, error)."""
    if not GroupMember.objects.filter(group=group, user=by, admin=True).exists():
        return 0, "Only group admins can add people."
    people, error = _check_people(by, group.kind, {"group": group}, ids)
    if error:
        return 0, error
    if not people:
        return 0, "Choose who to add."
    if group.members.count() + len(people) > group.limit:
        return 0, f"This group can have up to {group.limit} people."
    GroupMember.objects.bulk_create([GroupMember(group=group, user=p, added_by=by) for p in people], ignore_conflicts=True)
    note_added(group, by, people)
    return len(people), None


def remove(group, by, public_id):
    """An admin removes someone. Admins cannot be removed by others."""
    if not GroupMember.objects.filter(group=group, user=by, admin=True).exists():
        return "Only group admins can remove people."
    target = GroupMember.objects.filter(group=group, user__public_id=public_id).select_related("user").first()
    if target is None or target.user_id == by.pk:
        return "That person is not in the group."
    if target.admin:
        return "Admins leave the group themselves."
    target.delete()
    ConversationState.objects.filter(conversation__group=group, user=target.user).delete()
    return None


def make_admin(group, by, public_id):
    if not GroupMember.objects.filter(group=group, user=by, admin=True).exists():
        return "Only group admins can do that."
    if not GroupMember.objects.filter(group=group, user__public_id=public_id).update(admin=True):
        return "That person is not in the group."
    return None


def rename(group, by, name):
    if not GroupMember.objects.filter(group=group, user=by, admin=True).exists():
        return "Only group admins can rename the group."
    name = " ".join(str(name or "").split())[:60]
    if not name:
        return "Give the group a name."
    group.name = name
    group.save(update_fields=["name"])
    return None


def leave(group, user):
    """Leaves the group. When the last admin leaves, the longest standing member takes over; an empty group is removed."""
    with transaction.atomic():
        GroupMember.objects.filter(group=group, user=user).delete()
        ConversationState.objects.filter(conversation__group=group, user=user).delete()
        rest = group.members.order_by("joined_at")
        if not rest.exists():
            group.delete()
            return
        if not rest.filter(admin=True).exists():
            rest.filter(pk=rest.first().pk).update(admin=True)


def update_profile(group, by, name, about, photo=None, remove_photo=False):
    """An admin changes the name, the description or the photo. Returns an error or None."""
    from alumniconnect import thumbs
    from feed.uploads import UploadError, check as check_photo

    if not GroupMember.objects.filter(group=group, user=by, admin=True).exists():
        return "Only group admins can change the group."
    name = " ".join(str(name or "").split())[:60]
    if not name:
        return "Give the group a name."
    group.name, group.about = name, " ".join(str(about or "").split())[:300]
    fields = ["name", "about"]
    if photo is not None:
        try:
            data = check_photo(photo)
        except UploadError as exc:
            return str(exc)
        if data["kind"] != "image":
            return "Choose a photo for the group."
        if group.photo:
            thumbs.remove(group.photo)
            group.photo.delete(save=False)
        group.photo.save("photo.jpg", data["content"], save=False)
        fields.append("photo")
    elif remove_photo and group.photo:
        thumbs.remove(group.photo)
        group.photo.delete(save=False)
        fields.append("photo")
    group.save(update_fields=fields)
    return None


def new_link(group, by):
    """An admin replaces the invite link, so the old one stops working."""
    from .models import new_invite_code

    if not GroupMember.objects.filter(group=group, user=by, admin=True).exists():
        return "Only group admins can change the invite link."
    group.invite_code = new_invite_code()
    group.save(update_fields=["invite_code"])
    return None


def can_join(group, user):
    """Who an invite link lets in: the class of a classmates group, or people connected to someone already in a connections group."""
    if not User.objects.filter(members_q(), pk=user.pk).exists():
        return "Your membership needs to be approved first."
    if GroupMember.objects.filter(group=group, user=user).exists():
        return None
    if group.members.count() >= group.limit:
        return "This group is full."
    if group.kind == "classmates":
        if not User.objects.filter(batch_q(group.level, group.school_id, group.year), pk=user.pk).exists():
            return f"This group is for {group.batch_label}."
        return None
    ids = list(group.members.values_list("user_id", flat=True))
    if Block.objects.filter(Q(blocker=user, blocked_id__in=ids) | Q(blocker_id__in=ids, blocked=user)).exists():
        return "You cannot join this group."
    linked = Connection.objects.filter(status="accepted").filter(Q(from_user=user, to_user_id__in=ids) | Q(to_user=user, from_user_id__in=ids)).exists()
    return None if linked else "This group is for people connected to its members. Connect with someone in it first."


def join(user, code):
    """Joins through an invite link. Returns (group, error)."""
    group = ChatGroup.objects.select_related("school", "conversation").filter(invite_code=str(code or "")[:20]).first()
    if group is None:
        return None, "This invite link is no longer valid."
    if over_limit(f"join:{user.pk}", 30, 3600):
        return None, "Please wait a little before joining more groups."
    error = can_join(group, user)
    if error:
        return group, error
    _, made = GroupMember.objects.get_or_create(group=group, user=user)
    if made:
        from .services import send_message

        send_message(user, None, group.conversation, {"body": f"{user.first_name} joined the group."}, None)
    return group, None


def people(group, q=""):
    qs = group.members.select_related("user__profile")
    for word in (q or "").strip()[:60].split()[:3]:
        qs = qs.filter(Q(user__first_name__icontains=word) | Q(user__last_name__icontains=word))
    return qs


def note_added(group, by, people):
    from notifications.models import notify

    for person in people:
        notify(person, "message", f"{by.get_full_name()} added you to {group.name}", actor=by, link=f"/portal/messages/g/{group.public_id}/")


# ─────────────────────────────────────────────────────────────
# LISTS, UNREAD COUNTS AND TYPING
# ─────────────────────────────────────────────────────────────
def group_rows(user, kind="", q=""):
    """The member's groups, latest activity first, with the last line and unread count."""
    last = Message.objects.filter(conversation=OuterRef("conversation__pk")).exclude(hidden_for=user).order_by("-pk")
    state = ConversationState.objects.filter(conversation=OuterRef("conversation__pk"), user=user)
    qs = (ChatGroup.objects.filter(members__user=user).select_related("conversation", "school")
          .annotate(last_body=Subquery(last.values("body")[:1]), last_file=Subquery(last.values("file_name")[:1]),
                    last_share=Subquery(last.values("share_kind")[:1]), last_deleted=Subquery(last.values("deleted_at")[:1]),
                    last_sender=Subquery(last.values("sender__first_name")[:1]), last_sender_id=Subquery(last.values("sender_id")[:1]),
                    read_upto=Coalesce(Subquery(state.values("read_upto")[:1]), 0),
                    pinned_at=Subquery(state.values("pinned_at")[:1]), muted_until=Subquery(state.values("muted_until")[:1]),
                    size=Count("members", distinct=True))
          .order_by(F("pinned_at").desc(nulls_last=True), F("conversation__last_at").desc(nulls_last=True), "-pk"))
    if kind in dict(GROUP_KINDS):
        qs = qs.filter(kind=kind)
    for word in (q or "").strip()[:60].split()[:3]:
        qs = qs.filter(name__icontains=word)
    return qs


def describe_groups(items, user):
    items = list(items)
    unread = {}
    if items:
        for g in items:
            unread[g.pk] = (Message.objects.filter(conversation__group=g, pk__gt=g.read_upto, deleted_at__isnull=True)
                            .exclude(sender=user).exclude(hidden_for=user).count())
    now = timezone.now()
    for g in items:
        text = g.last_body or (f"Sent {g.last_file}" if g.last_file else {"post": "Shared a post", "job": "Shared a job", "mentor": "Shared a mentor"}.get(g.last_share or "", ""))
        if g.last_deleted:
            text = "Message deleted"
        if text:
            text = f"You: {text}" if g.last_sender_id == user.pk else f"{g.last_sender}: {text}"
        g.preview = text or f"{g.size} people"
        g.unread = unread.get(g.pk, 0)
        g.last_at = g.conversation.last_at
        g.pinned = g.pinned_at is not None
        g.muted = bool(g.muted_until and g.muted_until > now)
    return items


def typing_names(conv, user):
    """First names of people typing in a group right now."""
    if not conv:
        return []
    ids = list(GroupMember.objects.filter(group_id=conv.group_id).exclude(user=user).values_list("user_id", "user__first_name"))
    hits = cache.get_many([f"typing:{conv.pk}:{pk}" for pk, _ in ids])
    return [name for pk, name in ids if f"typing:{conv.pk}:{pk}" in hits][:3]


def typing_label(names):
    if not names:
        return ""
    if len(names) == 1:
        return f"{names[0]} is typing"
    return f"{', '.join(names)} are typing"


def seen_upto(conv, user):
    """The last of the member's own messages everyone else in the group has read."""
    others = list(ConversationState.objects.filter(conversation=conv).exclude(user=user).values_list("read_upto", flat=True))
    count = GroupMember.objects.filter(group_id=conv.group_id).exclude(user=user).count()
    if not count or len(others) < count:
        return 0
    least = min(others)
    return conv.messages.filter(sender=user, pk__lte=least).order_by("-pk").values_list("pk", flat=True).first() or 0
