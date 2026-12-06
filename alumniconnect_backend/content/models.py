from django.core.validators import FileExtensionValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from alumniconnect.validators import max_5mb

IMAGE_TYPES = FileExtensionValidator(["jpg", "jpeg", "png", "webp"])
TOPIC_KINDS = [("blog", "Blog"), ("story", "Where they are now"), ("field", "Member fields")]
TOPIC_COLOURS = [("maroon", "Maroon"), ("teal", "Teal"), ("brass", "Brass")]


class Topic(models.Model):
    """Filter chips for the blog, the Where they are now section and the member network, edited in management."""

    kind = models.CharField(max_length=10, choices=TOPIC_KINDS)
    name = models.CharField(max_length=60)
    colour = models.CharField(max_length=10, choices=TOPIC_COLOURS, default="maroon")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["kind", "order", "name"]
        constraints = [models.UniqueConstraint(fields=["kind", "name"], name="unique_topic")]

    def __str__(self):
        return self.name


class Published(models.Model):
    is_published = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class FeaturedProfile(Published):
    """Cards in the hero slideshow."""

    name = models.CharField(max_length=80)
    class_label = models.CharField(max_length=40, help_text="For example Class of 2012")
    role = models.CharField(max_length=80, help_text="For example Architect, Dar es Salaam")
    tag = models.CharField(max_length=30, blank=True, help_text="Short label such as Mentor or Hiring")
    note = models.CharField(max_length=60, blank=True)
    photo = models.ImageField(upload_to="featured/", validators=[max_5mb, IMAGE_TYPES])

    class Meta:
        ordering = ["order", "-created_at"]

    def __str__(self):
        return self.name


class Story(Published):
    name = models.CharField(max_length=80)
    subtitle = models.CharField(max_length=120, help_text="For example Class of 2009. Civil engineer, Dodoma")
    quote = models.CharField(max_length=240)
    topic = models.ForeignKey(Topic, null=True, blank=True, on_delete=models.SET_NULL, limit_choices_to={"kind": "story"})
    photo = models.ImageField(upload_to="stories/", blank=True, validators=[max_5mb, IMAGE_TYPES])

    class Meta:
        ordering = ["order", "-created_at"]
        verbose_name_plural = "stories"

    def __str__(self):
        return self.name


class Testimonial(Published):
    name = models.CharField(max_length=80)
    class_year = models.PositiveSmallIntegerField()
    quote = models.CharField(max_length=400)
    photo = models.ImageField(upload_to="testimonials/", blank=True, validators=[max_5mb, IMAGE_TYPES])

    class Meta:
        ordering = ["order", "-created_at"]

    def __str__(self):
        return self.name

    @property
    def decade(self):
        return f"{self.class_year // 10 * 10}s"


class BlogPost(models.Model):
    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True, blank=True)
    topic = models.ForeignKey(Topic, null=True, blank=True, on_delete=models.SET_NULL, limit_choices_to={"kind": "blog"})
    cover = models.ImageField(upload_to="blog/", blank=True, validators=[max_5mb, IMAGE_TYPES])
    excerpt = models.CharField(max_length=300, blank=True)
    body = models.TextField()
    is_published = models.BooleanField(default=True)
    published_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-published_at"]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:160] or "post"
            slug, n = base, 2
            while BlogPost.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("website:blog_detail", args=[self.slug])


class Partner(Published):
    name = models.CharField(max_length=120)
    logo = models.ImageField(upload_to="partners/", validators=[max_5mb, IMAGE_TYPES])
    website = models.URLField(blank=True)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class Question(Published):
    question = models.CharField(max_length=160)
    answer = models.TextField()

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.question
