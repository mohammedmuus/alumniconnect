"""
Groups notes that say the same thing about the same place on the same day,
as LinkedIn does: "Amina Juma and 2 others commented on your post."
"""
from django.utils import timezone


def _rest(note):
    """The words after the actor's name, or None when the note does not start with it."""
    if not note.actor_id:
        return None
    name = str(note.actor)
    return note.text[len(name):] if name and note.text.startswith(name) else None


def group_notes(notes):
    """Notes newest first in, groups newest first out. Each group is its newest note with
    ids, others and a combined text; a note that matches nothing stays on its own."""
    groups, by_key = [], {}
    for n in notes:
        rest = _rest(n)
        key = (n.kind, n.link, rest, timezone.localdate(n.created_at)) if rest is not None and n.link else None
        lead = by_key.get(key) if key else None
        if lead is None:
            n.ids, n.actors, n.rest = [n.pk], [n.actor_id] if n.actor_id else [], rest
            n.fresh = getattr(n, "fresh", n.read_at is None)
            groups.append(n)
            if key:
                by_key[key] = n
            continue
        lead.ids.append(n.pk)
        lead.fresh = lead.fresh or getattr(n, "fresh", n.read_at is None)
        if n.actor_id not in lead.actors:
            lead.actors.append(n.actor_id)
            lead.extra = getattr(lead, "extra", []) + [n.actor]
    for g in groups:
        g.others = len(g.actors) - 1 if g.actors else 0
        if g.others == 1:
            g.text = f"{g.actor} and {g.extra[0]}{g.rest}"
        elif g.others > 1:
            g.text = f"{g.actor} and {g.others} others{g.rest}"
    return groups
