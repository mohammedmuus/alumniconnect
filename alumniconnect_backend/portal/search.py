from django.db.models import Case, IntegerField, Q, When
from django.utils import timezone

KINDS = [("all", "All"), ("people", "People"), ("posts", "Posts"), ("events", "Events"), ("jobs", "Jobs"), ("mentors", "Mentors")]


# ─────────────────────────────────────────────────────────────
# SEARCH ACROSS THE NETWORK
# One search for the portal and the apps: members, posts, events, jobs
# and mentors, each limited to what the member is allowed to see.
# ─────────────────────────────────────────────────────────────
def search(user, q, kind="all", limit=5, page=1):
    """
    Returns a dict of result lists for the kinds asked for. Each list holds
    model objects. One kind at a time comes in pages; "more" says whether
    another page follows.
    """
    from events.models import Event
    from feed.models import Post
    from feed.views import annotated
    from mentoring.models import MentorOffer
    from network.models import Block
    from network.views import members, with_states
    from portal.views_jobs import _open_jobs

    q = (q or "").strip()[:80]
    kind = kind if kind in dict(KINDS) else "all"
    words = q.split()[:4]
    out = {}
    if len(q) < 2:
        return {"more": False}
    want = (lambda k: kind in ("all", k))
    start = max(0, (page - 1) * limit) if kind != "all" else 0
    window = slice(start, start + limit + 1)

    if want("people"):
        qs = members().filter(show_in_search=True).exclude(user=user).exclude(user_id__in=Block.ids(user))
        for w in words:
            qs = qs.filter(Q(user__first_name__icontains=w) | Q(user__last_name__icontains=w) | Q(headline__icontains=w)
                           | Q(workplace__icontains=w, show_workplace=True) | Q(city__icontains=w) | Q(member_id__iexact=w))
        out["people"] = with_states(user, qs.order_by("user__first_name", "user__last_name")[window])

    if want("posts"):
        qs = Post.visible_to(user).filter(status="published", body__icontains=q)
        out["posts"] = list(annotated(user, qs)[window])

    if want("events"):
        qs = Event.objects.filter(status="published").filter(Q(title__icontains=q) | Q(place__icontains=q) | Q(description__icontains=q))
        now = timezone.now()
        ordered = qs.annotate(past=Case(When(starts_at__lt=now, then=1), default=0, output_field=IntegerField())).order_by("past", "starts_at")
        out["events"] = list(ordered[window])

    if want("jobs"):
        qs = _open_jobs().filter(Q(title__icontains=q) | Q(workplace__icontains=q) | Q(location__icontains=q))
        out["jobs"] = list(qs.order_by("-created_at")[window])

    if want("mentors"):
        qs = MentorOffer.objects.filter(is_open=True, mentor__is_active=True).exclude(mentor=user).select_related("mentor__profile")
        qs = qs.filter(Q(mentor__first_name__icontains=q) | Q(mentor__last_name__icontains=q) | Q(topics__icontains=q) | Q(about__icontains=q))
        out["mentors"] = list(qs.order_by("mentor__first_name")[window])
    more = any(len(v) > limit for v in out.values())
    return {k: v[:limit] for k, v in out.items()} | {"more": more}
