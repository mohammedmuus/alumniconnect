from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import PostMedia


@receiver(post_delete, sender=PostMedia)
def remove_file(sender, instance, **kwargs):
    if instance.file:
        instance.file.delete(save=False)
