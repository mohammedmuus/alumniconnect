from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Message


@receiver(post_delete, sender=Message)
def remove_file(sender, instance, **kwargs):
    if instance.file:
        instance.file.delete(save=False)
