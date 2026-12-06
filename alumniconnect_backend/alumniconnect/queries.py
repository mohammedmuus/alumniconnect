from urllib.parse import urlencode

from django.db.models import Q


# ─────────────────────────────────────────────────────────────
# LIST SEARCH
# The same search box on every list, on the portal and in the apps:
# each word must match one of the fields.
# ─────────────────────────────────────────────────────────────
def words(q):
    return (q or "").strip()[:80].split()[:4]


def match_words(qs, q, *fields):
    for word in words(q):
        cond = Q()
        for field in fields:
            cond |= Q(**{f"{field}__icontains": word})
        qs = qs.filter(cond)
    return qs


def match_list(items, q, text):
    """The same rule for lists built in Python. text(item) returns the words to search."""
    found = words(q)
    if not found:
        return list(items)
    return [i for i in items if all(w.lower() in text(i).lower() for w in found)]


def keep(**params):
    """Query string that keeps the search and tab when moving between pages."""
    return urlencode({k: v for k, v in params.items() if v})
