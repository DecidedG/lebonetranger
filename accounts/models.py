from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Account(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    tel = models.CharField(max_length=20)

    # Set when the member clicks the link in the verification email.
    # Keeps "has verified their email" separate from "is_active", which an
    # administrator also uses to suspend an account.
    email_verified_at = models.DateTimeField(null=True, blank=True)

    # E-mail when someone writes to you (at most one per conversation until you read it).
    notify_messages = models.BooleanField(default=True)
    # E-mail when a new listing matches one of your routes (requests, trips or saved alerts).
    notify_alerts = models.BooleanField(default=True)
    # Language of the e-mails we send; updated when the member uses the FR/EN switch.
    language = models.CharField(max_length=8, default="fr")

    def __str__(self):
        return self.user.username


def email_is_verified(user):
    """
    True once the member has confirmed their email address.

    Accounts created outside the sign-up form (for example with
    `createsuperuser`) have no Account row; they count as verified when active.
    """
    account = getattr(user, "account", None)
    if account is None:
        return user.is_active
    return account.email_verified_at is not None


class UserRating(models.Model):

    rater = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="given_ratings"
    )

    rated_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="received_ratings"
    )

    conversation = models.ForeignKey(
        "messaging.Conversation",
        on_delete=models.CASCADE,
        related_name="user_ratings"
    )

    score = models.PositiveSmallIntegerField()

    comment = models.TextField(
        max_length=1000,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["rater", "rated_user"],
                name="unique_rating_per_user_pair"
            ),

            models.CheckConstraint(
                condition=Q(score__gte=1) & Q(score__lte=5),
                name="user_rating_score_1_to_5"
            ),

            models.CheckConstraint(
                condition=~Q(rater=F("rated_user")),
                name="user_cannot_rate_self"
            ),
        ]

    def __str__(self):
        return f"{self.rater.username} rated {self.rated_user.username}: {self.score}/5"


def public_name(user):
    """How a member appears to others: "Karim H.", never the full last name."""
    first = (user.first_name or "").strip()
    last = (user.last_name or "").strip()
    if not first:
        return user.username
    return f"{first} {last[0].upper()}." if last else first
