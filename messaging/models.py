from django.conf import settings
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.db.models import Exists, F, OuterRef, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from .attachments import attachment_path, size_label

MESSAGE_MAX_LENGTH = 2000


class Conversation(models.Model):
    # The two participants are always stored with the smaller user id in
    # person1, so each pair of members has exactly one conversation.
    person1 = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversations_as_person1"
    )

    person2 = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversations_as_person2"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    person1_deleted = models.BooleanField(default=False)
    person2_deleted = models.BooleanField(default=False)

    # When each participant last opened the conversation; a message from the
    # other person after this moment makes the conversation "unread".
    person1_last_read_at = models.DateTimeField(null=True, blank=True)
    person2_last_read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(person1__lt=F("person2")),
                name="conversation_person1_lt_person2",
            ),
            models.UniqueConstraint(
                fields=["person1", "person2"],
                name="unique_conversation_pair",
            ),
        ]

    @staticmethod
    def ordered_pair(user_a, user_b):
        return (user_a, user_b) if user_a.pk < user_b.pk else (user_b, user_a)

    @classmethod
    def between(cls, user_a, user_b):
        """The conversation between two members, or None."""
        person1, person2 = cls.ordered_pair(user_a, user_b)
        return cls.objects.filter(person1=person1, person2=person2).first()

    @classmethod
    def get_or_create_between(cls, user_a, user_b):
        person1, person2 = cls.ordered_pair(user_a, user_b)
        return cls.objects.get_or_create(person1=person1, person2=person2)

    def other_participant(self, user):
        return self.person2 if self.person1_id == user.pk else self.person1

    def restore_for(self, user):
        """Show the conversation again in this member's inbox."""
        field = "person1_deleted" if self.person1_id == user.pk else "person2_deleted"
        if getattr(self, field):
            setattr(self, field, False)
            self.save(update_fields=[field])


    def mark_read_by(self, user):
        field = "person1_last_read_at" if self.person1_id == user.pk else "person2_last_read_at"
        type(self).objects.filter(pk=self.pk).update(**{field: timezone.now()})

    def unread_count_for(self, user):
        """Messages from the other person that this member has not opened yet."""
        last_read = self.person1_last_read_at if self.person1_id == user.pk else self.person2_last_read_at
        pending = self.messages.exclude(sender=user)
        if last_read is not None:
            pending = pending.filter(created_at__gt=last_read)
        return pending.count()

    def both_participants_have_written(self):
        """Ratings are only allowed once both members have actually talked."""
        senders = set(self.messages.values_list("sender_id", flat=True).distinct())
        return {self.person1_id, self.person2_id} <= senders


class Message(models.Model):

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="messages"
    )

    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_messages"
    )
    # Text, a file, or both.
    content = models.TextField(max_length=MESSAGE_MAX_LENGTH, blank=True)
    attachment = models.FileField(upload_to=attachment_path, blank=True)
    attachment_name = models.CharField(max_length=150, blank=True)
    attachment_size = models.PositiveIntegerField(null=True, blank=True)
    attachment_kind = models.CharField(max_length=5, blank=True)  # "image" or "pdf"

    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_image(self):
        return self.attachment_kind == "image"

    @property
    def attachment_size_label(self):
        return size_label(self.attachment_size)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["conversation", "created_at"], name="message_conversation_time_idx"),
        ]


class UserReport(models.Model):

    REASON_CHOICES = [
        ("harassment", _("Harcèlement ou intimidation")),
        ("fraud", _("Arnaque ou tentative de fraude")),
        ("spam", _("Spam ou messages répétitifs")),
        ("inappropriate", _("Messages inappropriés")),
        ("fake_profile", _("Faux profil ou usurpation d'identité")),
        ("other", _("Autre")),
    ]

    STATUS_CHOICES = [
        ("pending", _("En attente")),
        ("reviewed", _("Examiné")),
        ("dismissed", _("Rejeté")),
        ("actioned", _("Action prise")),
    ]

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="user_reports_submitted"
    )

    reported_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="user_reports_received"
    )

    reason = models.CharField(
        max_length=30,
        choices=REASON_CHOICES
    )

    description = models.TextField(
        blank=True,
        max_length=1000
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["reporter", "reported_user"],
                name="unique_user_report"
            )
        ]

        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.reporter.username} reported {self.reported_user.username}"




def unread_conversations(user):
    """
    Conversations in this member's inbox holding at least one message from the
    other person that arrived after the member last opened the conversation.
    """
    from_other = Message.objects.filter(conversation=OuterRef("pk")).exclude(sender=user)

    return Conversation.objects.annotate(
        has_message_from_other=Exists(from_other),
        new_for_person1=Exists(from_other.filter(created_at__gt=OuterRef("person1_last_read_at"))),
        new_for_person2=Exists(from_other.filter(created_at__gt=OuterRef("person2_last_read_at"))),
    ).filter(
        (
            Q(person1=user, person1_deleted=False)
            & (Q(new_for_person1=True) | Q(person1_last_read_at__isnull=True, has_message_from_other=True))
        )
        | (
            Q(person2=user, person2_deleted=False)
            & (Q(new_for_person2=True) | Q(person2_last_read_at__isnull=True, has_message_from_other=True))
        )
    )


@receiver(post_delete, sender=Message)
def _delete_attachment_file(sender, instance, **kwargs):
    """Deleting a message (or the account behind it) also deletes its file from disk."""
    if instance.attachment:
        instance.attachment.delete(save=False)
