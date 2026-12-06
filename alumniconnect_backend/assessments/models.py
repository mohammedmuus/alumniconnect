from django.conf import settings
from django.db import models
from django.utils import timezone

QUESTION_KINDS = [("choice", "Multiple choice"), ("short", "Short answer")]
TEST_INVITE_STATUS = [("invited", "Not started"), ("started", "In progress"), ("submitted", "Submitted")]


# ─────────────────────────────────────────────────────────────
# APTITUDE TESTS
# Multiple choice answers are marked as soon as the test is sent in.
# Short answers wait for the poster to mark them.
# ─────────────────────────────────────────────────────────────
class Test(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tests_owned")
    job = models.ForeignKey("jobs.Job", null=True, blank=True, on_delete=models.CASCADE, related_name="tests")
    title = models.CharField(max_length=160)
    instructions = models.TextField(max_length=1500, blank=True)
    minutes = models.PositiveSmallIntegerField(default=30, help_text="Time allowed once the test is opened")
    closes_at = models.DateTimeField(null=True, blank=True, verbose_name="Last day to take it")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @property
    def max_score(self):
        return sum(q.points for q in self.questions.all())

    @property
    def is_closed(self):
        return bool(self.closes_at and self.closes_at < timezone.now())


class Question(models.Model):
    test = models.ForeignKey(Test, on_delete=models.CASCADE, related_name="questions")
    order = models.PositiveSmallIntegerField(default=0)
    text = models.TextField(max_length=1000)
    kind = models.CharField(max_length=8, choices=QUESTION_KINDS, default="choice")
    choices = models.JSONField(default=list, blank=True)
    answer = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Position of the right choice, starting at 0")
    points = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["order", "pk"]

    def __str__(self):
        return self.text[:60]


class TestInvite(models.Model):
    test = models.ForeignKey(Test, on_delete=models.CASCADE, related_name="invites")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="test_invites")
    status = models.CharField(max_length=10, choices=TEST_INVITE_STATUS, default="invited")
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    score = models.PositiveSmallIntegerField(null=True, blank=True)
    needs_marking = models.BooleanField(default=False)

    class Meta:
        ordering = ["-score", "submitted_at"]
        constraints = [models.UniqueConstraint(fields=["test", "user"], name="one_test_invite_per_member")]

    def __str__(self):
        return f"{self.user}: {self.test}"

    def ends_at(self):
        from datetime import timedelta

        return self.started_at + timedelta(minutes=self.test.minutes) if self.started_at else None

    def time_left(self):
        end = self.ends_at()
        return max(0, int((end - timezone.now()).total_seconds())) if end else self.test.minutes * 60


class Answer(models.Model):
    invite = models.ForeignKey(TestInvite, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="answers")
    choice = models.PositiveSmallIntegerField(null=True, blank=True)
    text = models.TextField(max_length=3000, blank=True)
    points = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["invite", "question"], name="one_answer_per_question")]
