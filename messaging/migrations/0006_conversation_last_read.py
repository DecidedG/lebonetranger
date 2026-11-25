from django.db import migrations, models
from django.utils import timezone


def mark_existing_conversations_read(apps, schema_editor):
    """Existing conversations start as read, so nobody sees old messages flagged as new."""
    Conversation = apps.get_model("messaging", "Conversation")
    now = timezone.now()
    Conversation.objects.update(person1_last_read_at=now, person2_last_read_at=now)


class Migration(migrations.Migration):

    dependencies = [
        ("messaging", "0005_conversation_pair_constraints_message_limits"),
    ]

    operations = [
        migrations.AddField(
            model_name="conversation",
            name="person1_last_read_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="conversation",
            name="person2_last_read_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(mark_existing_conversations_read, migrations.RunPython.noop),
    ]