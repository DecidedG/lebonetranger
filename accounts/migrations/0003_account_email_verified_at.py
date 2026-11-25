from django.db import migrations, models


def mark_existing_active_accounts_verified(apps, schema_editor):
    """
    Members who are already active verified their email under the old flow
    (activation only happened through the verification link). Record that,
    using their sign-up date as the best available timestamp.
    """
    Account = apps.get_model("accounts", "Account")
    for account in Account.objects.select_related("user").filter(user__is_active=True):
        account.email_verified_at = account.user.date_joined
        account.save(update_fields=["email_verified_at"])


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_remove_account_rate_userrating"),
    ]

    operations = [
        migrations.AddField(
            model_name="account",
            name="email_verified_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(
            mark_existing_active_accounts_verified,
            migrations.RunPython.noop,
        ),
    ]
