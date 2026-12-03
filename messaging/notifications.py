"""E-mail a member when someone writes to them.

One e-mail per conversation until they open it: it goes out for the first
unread message only, so five messages in a row send one e-mail. Members can
turn it off in Mon compte. A failure to send never blocks the message itself.
"""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext as _

from accounts.models import public_name

logger = logging.getLogger("lebonetranger")


def _account(user):
    return getattr(user, "account", None)


def notify_new_message(request, conversation, message):
    recipient = conversation.other_participant(message.sender)
    account = _account(recipient)
    wants = account.notify_messages if account is not None else True
    if not (wants and recipient.email and recipient.is_active):
        return False
    # Only the first unread message triggers an e-mail.
    if conversation.unread_count_for(recipient) != 1:
        return False

    sender_name = public_name(message.sender)
    language = getattr(account, "language", None) or settings.LANGUAGE_CODE
    with translation.override(language):
        subject = _("%(name)s vous a écrit sur LeBonEtranger") % {"name": sender_name}
        body = render_to_string("messaging/new_message_email.txt", {
            "recipient_name": recipient.first_name or recipient.username,
            "sender_name": sender_name,
            "excerpt": message.content[:280] or (
                _("📎 Une photo") if message.is_image else _("📎 Un document PDF")),
            "link": request.build_absolute_uri(reverse("chat", args=[conversation.pk])),
            "settings_link": request.build_absolute_uri(reverse("account")),
        })
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [recipient.email], fail_silently=False)
        return True
    except Exception:  # the message is saved either way; just log the failure
        logger.exception("Could not send new-message e-mail to user %s", recipient.pk)
        return False
