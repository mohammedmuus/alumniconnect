"""
Why a member is suggested, in a short line, as LinkedIn shows under
"People you may know": the class you share, the school, mutual
connections or the city.
"""
from django.db.models import Q

from .models import Connection


def _mutual_counts(user, ids):
    mine = set(Connection.connected_ids(user))
    if not mine or not ids:
        return {}
    counts = {i: 0 for i in ids}
    rows = Connection.objects.filter(status="accepted").filter(
        Q(from_user_id__in=ids, to_user_id__in=mine) | Q(to_user_id__in=ids, from_user_id__in=mine)).values_list("from_user_id", "to_user_id")
    for a, b in rows:
        counts[a if a in counts else b] += 1
    return counts


def _schools(profile):
    return {s.pk: s for s in (profile.olevel_school, profile.alevel_school) if s}


def add_reasons(viewer, profiles):
    """Sets .reason on each suggested profile and returns them."""
    me = viewer.profile
    my_classes, my_schools = set(me.classes), _schools(me)
    mutual = _mutual_counts(viewer, [p.user_id for p in profiles])
    for p in profiles:
        parts = []
        shared = next(((s, y) for s, y in p.classes if (s, y) in my_classes), None)
        if shared:
            parts.append(f"In your class at {my_schools[shared[0]].name}, {shared[1]}" if shared[0] in my_schools else "In your class")
        else:
            school = next((my_schools[s] for s, _y in p.classes if s in my_schools), None)
            if school:
                parts.append(f"Also studied at {school.name}")
        n = mutual.get(p.user_id, 0)
        if n:
            parts.append(f"{n} mutual connection{'s' if n != 1 else ''}")
        if not parts and me.city and p.city and me.city.strip().lower() == p.city.strip().lower():
            parts.append(f"Also in {p.city}")
        p.reason = ". ".join(parts) or "New member"
    return profiles
