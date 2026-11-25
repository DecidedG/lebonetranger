from django.db import migrations


def normalise_pairs(apps, schema_editor):
    """
    Prepare existing conversations for the "one conversation per pair"
    constraint added in the next migration:

    - store each pair with the smaller user id in person1 (swapping the
      per-person "deleted" flags with it);
    - merge any duplicate conversations between the same two members into
      the oldest one, keeping every message and rating.
    """
    Conversation = apps.get_model("messaging", "Conversation")
    Message = apps.get_model("messaging", "Message")
    UserRating = apps.get_model("accounts", "UserRating")

    kept = {}

    for conversation in Conversation.objects.order_by("created_at", "id"):
        if conversation.person1_id == conversation.person2_id:
            # Impossible through the site (members cannot contact themselves).
            conversation.delete()
            continue

        if conversation.person1_id > conversation.person2_id:
            conversation.person1_id, conversation.person2_id = (
                conversation.person2_id,
                conversation.person1_id,
            )
            conversation.person1_deleted, conversation.person2_deleted = (
                conversation.person2_deleted,
                conversation.person1_deleted,
            )
            conversation.save()

        pair = (conversation.person1_id, conversation.person2_id)
        original = kept.get(pair)

        if original is None:
            kept[pair] = conversation
            continue

        Message.objects.filter(conversation=conversation).update(conversation=original)
        UserRating.objects.filter(conversation=conversation).update(conversation=original)
        original.person1_deleted = original.person1_deleted and conversation.person1_deleted
        original.person2_deleted = original.person2_deleted and conversation.person2_deleted
        original.save()
        conversation.delete()


class Migration(migrations.Migration):

    dependencies = [
        ("messaging", "0003_userreport"),
        ("accounts", "0002_remove_account_rate_userrating"),
    ]

    operations = [
        migrations.RunPython(normalise_pairs, migrations.RunPython.noop),
    ]
