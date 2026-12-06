import secrets

from django.db import migrations, models

import alumniconnect.storage
import messaging.models


def fill_codes(apps, schema_editor):
    ChatGroup = apps.get_model("messaging", "ChatGroup")
    for g in ChatGroup.objects.all():
        g.invite_code = secrets.token_urlsafe(9)
        g.save(update_fields=["invite_code"])


class Migration(migrations.Migration):

    dependencies = [
        ("messaging", "0005_groups_sharing"),
    ]

    operations = [
        migrations.AddField(
            model_name="chatgroup",
            name="about",
            field=models.CharField(blank=True, help_text="What the group is about, shown at the top of the chat", max_length=300),
        ),
        migrations.AddField(
            model_name="chatgroup",
            name="photo",
            field=models.ImageField(blank=True, max_length=200, storage=alumniconnect.storage.private_storage, upload_to=messaging.models.group_photo_path),
        ),
        migrations.AddField(
            model_name="chatgroup",
            name="invite_code",
            field=models.CharField(editable=False, max_length=20, null=True),
        ),
        migrations.RunPython(fill_codes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="chatgroup",
            name="invite_code",
            field=models.CharField(default=messaging.models.new_invite_code, editable=False, max_length=20, unique=True),
        ),
    ]
