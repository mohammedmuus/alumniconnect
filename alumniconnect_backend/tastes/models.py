"""
What each member wants to see more or less of. Interests are chosen by the
member; taste scores grow from what they read and do and shrink when they
ask to see fewer posts like one.
"""
import re

from django.conf import settings
from django.db import models

# ─────────────────────────────────────────────────────────────
# INTERESTS
# Named in management, each with the words that mark a post, job or
# event as being about it.
# ─────────────────────────────────────────────────────────────


class Interest(models.Model):
    name = models.CharField(max_length=40, unique=True)
    keywords = models.TextField(help_text="Words and short phrases, separated by commas. A post, job or event that uses one is about this interest.")
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True, verbose_name="Shown to members")

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name

    @property
    def pattern(self):
        words = [w.strip().lower() for w in self.keywords.split(",") if w.strip()]
        words.append(self.name.lower())
        return re.compile(r"\b(" + "|".join(re.escape(w) for w in sorted(set(words), key=len, reverse=True)) + r")\b", re.I) if words else None


class MemberInterest(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="interests")
    interest = models.ForeignKey(Interest, on_delete=models.CASCADE, related_name="members")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "interest"], name="one_interest_choice")]


class TasteScore(models.Model):
    """A running score per member and interest. Reading and acting raise it; See fewer lowers it."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tastes")
    interest = models.ForeignKey(Interest, on_delete=models.CASCADE, related_name="+")
    score = models.FloatField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "interest"], name="one_taste_score")]


class HiddenPost(models.Model):
    """A post the member asked to see fewer of. It leaves their feed."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="hidden_posts")
    post = models.ForeignKey("feed.Post", on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "post"], name="hide_post_once")]
