from django.db import transaction


def erase_member(user):
    """
    Removes a member's sign in, profile, posts, messages and files. Gift and
    registration records stay for the accounts, with the name taken off.
    """
    with transaction.atomic():
        profile = getattr(user, "profile", None)
        for field in ("photo", "cover", "cv"):
            stored = getattr(profile, field, None) if profile else None
            if stored:
                stored.delete(save=False)
        user.donations.update(name="Closed account", email="", phone="", user=None)
        user.registrations.update(name="Closed account", email="", phone="", user=None)
        user.delete()
