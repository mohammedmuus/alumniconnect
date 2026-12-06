"""
Matching content to interests, learning from what members do, and ranking
posts, jobs, events and mentors for each member.
"""
from django.core.cache import cache
from django.db.models import F

from .models import HiddenPost, Interest, MemberInterest, TasteScore

# How much each thing a member does says about their taste.
WEIGHTS = {"view": 0.5, "open": 1.5, "like": 3, "comment": 4, "save": 4, "share": 4, "apply": 6, "register": 6, "mentoring": 6, "fewer": -8}
CHOSEN_BOOST = 6
CACHE_KEY = "tastes:interests"


def interests():
    """Active interests with their compiled patterns, cached for ten minutes."""
    found = cache.get(CACHE_KEY)
    if found is None:
        found = [(i.pk, i.name, i.pattern) for i in Interest.objects.filter(is_active=True)]
        cache.set(CACHE_KEY, found, 600)
    return found


def forget_cache():
    cache.delete(CACHE_KEY)


def topics_of(text):
    """The interest ids a piece of text is about."""
    text = text or ""
    return {pk for pk, _name, pattern in interests() if pattern is not None and pattern.search(text)}


def text_of_post(post):
    parts = [post.body or ""]
    if getattr(post, "job_id", None) and post.job:
        parts += [post.job.title, post.job.description or ""]
    if getattr(post, "event_id", None) and post.event:
        parts += [post.event.title, getattr(post.event, "description", "") or ""]
    return " ".join(parts)


def chosen(user):
    return set(MemberInterest.objects.filter(user=user).values_list("interest_id", flat=True))


def scores(user):
    return dict(TasteScore.objects.filter(user=user).values_list("interest_id", "score"))


def learn(user, topic_ids, action):
    """Moves the member's score for each topic by the weight of what they did."""
    weight = WEIGHTS.get(action, 0)
    if not weight or not topic_ids or not getattr(user, "is_authenticated", False):
        return
    for pk in topic_ids:
        row, _ = TasteScore.objects.get_or_create(user=user, interest_id=pk)
        TasteScore.objects.filter(pk=row.pk).update(score=F("score") + weight)


def learn_from_post(user, post, action):
    learn(user, topics_of(text_of_post(post)), action)


def fewer(user, post):
    """See fewer posts like this: the post leaves the feed and its topics count against it."""
    HiddenPost.objects.get_or_create(user=user, post=post)
    learn_from_post(user, post, "fewer")


def hidden_ids(user):
    return HiddenPost.objects.filter(user=user).values_list("post_id", flat=True)


def taste_of(text, picked, score_map):
    """How much a member should like a piece of text: chosen interests plus learned scores."""
    total = 0.0
    for pk in topics_of(text):
        total += (CHOSEN_BOOST if pk in picked else 0) + max(min(score_map.get(pk, 0), 30), -30) * 0.4
    return total


def disliked(text, score_map, limit=-8):
    """True when every topic of the text is one the member keeps asking to see fewer of."""
    ids = topics_of(text)
    return bool(ids) and all(score_map.get(pk, 0) <= limit for pk in ids)


def rank(items, user, text_for, base=lambda item: 0.0):
    """Sorts items by base score plus the member's taste for each, best first."""
    picked, score_map = chosen(user), scores(user)
    return sorted(items, key=lambda it: base(it) + taste_of(text_for(it), picked, score_map), reverse=True)


def set_chosen(user, ids):
    valid = set(Interest.objects.filter(is_active=True, pk__in=ids).values_list("pk", flat=True))
    MemberInterest.objects.filter(user=user).exclude(interest_id__in=valid).delete()
    for pk in valid - chosen(user):
        MemberInterest.objects.create(user=user, interest_id=pk)
    return sorted(valid)


def picks(user, limit=3):
    """Jobs, events and mentors the member is most likely to want, from their interests and what they do."""
    from feed.views import open_mentors
    from portal.views_events import _listing
    from portal.views_jobs import _open_jobs

    picked, score_map = chosen(user), scores(user)

    def best(items, text_for, base):
        return sorted(items, key=lambda it: base(it) + taste_of(text_for(it), picked, score_map), reverse=True)[:limit]

    jobs = list(_open_jobs().exclude(owner=user).order_by("-created_at")[:60])
    events = list(_listing(user, "upcoming")[:60])
    mentors = open_mentors(user, limit=60)
    return {
        "jobs": best(jobs, lambda j: f"{j.title} {j.description}", lambda j: 0.0),
        "events": best(events, lambda e: f"{e.title} {e.description}", lambda e: 0.0),
        "mentors": best(mentors, lambda o: f"{o.about} {' '.join(o.topic_list)}", lambda o: 0.0),
    }
