from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.core.exceptions import ValidationError
from django.db.models import Avg, Count, F, OuterRef, Q, Subquery
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET
from django.utils.translation import gettext as _

from accounts import ratelimit
from accounts.forms import UserRatingForm
from accounts.models import UserRating

from .attachments import ACCEPT, CONTENT_TYPES, prepare_attachment
from .models import MESSAGE_MAX_LENGTH, Conversation, Message, UserReport, unread_conversations
from .notifications import notify_new_message


def _too_many_messages():
    return _("Vous avez envoyé beaucoup de messages en peu de temps. Patientez quelques minutes avant de continuer.")


def _user_conversations(user):
    return Conversation.objects.filter(Q(person1=user) | Q(person2=user))


def _clean_message(request):
    """
    Read the message typed in the chat box, and the file attached to it if any.
    Returns {"content", "file"}, or None after adding an explanation for the member.
    """
    content = request.POST.get("content", "").strip()
    upload = request.FILES.get("attachment")

    if not content and not upload:
        return None

    prepared = None
    if upload:
        if ratelimit.hit("attachment", request.user.pk, limit=30, window_seconds=3600):
            messages.error(request, _("Vous avez envoyé beaucoup de fichiers. Réessayez dans une heure."))
            return None
        try:
            prepared = prepare_attachment(upload)
        except ValidationError as error:
            messages.error(request, error.messages[0])
            return None

    if len(content) > MESSAGE_MAX_LENGTH:
        messages.error(
            request,
            _("Votre message est trop long (%(length)d caractères). La limite est de %(max)d caractères.")
            % {"length": len(content), "max": MESSAGE_MAX_LENGTH}
        )
        return None

    if ratelimit.hit("message", request.user.pk, limit=60, window_seconds=600):
        messages.error(request, _too_many_messages())
        return None

    return {"content": content, "file": prepared}


def _create_message(conversation, sender, cleaned):
    message = Message(conversation=conversation, sender=sender, content=cleaned["content"])
    if cleaned["file"]:
        kind, data, name = cleaned["file"]
        message.attachment_kind = kind
        message.attachment_name = name
        message.attachment_size = data.size
        message.attachment.save(data.name, data, save=False)
    message.save()
    return message


@login_required
def inbox(request):
    me = request.user

    last_message = Message.objects.filter(
        conversation=OuterRef("pk")
    ).order_by("-created_at", "-id")

    conversations = list(
        Conversation.objects.filter(
            Q(person1=me, person1_deleted=False) |
            Q(person2=me, person2_deleted=False)
        ).select_related(
            "person1", "person2"
        ).annotate(
            last_message_at=Subquery(last_message.values("created_at")[:1]),
            last_message_content=Subquery(last_message.values("content")[:1]),
            last_message_file=Subquery(last_message.values("attachment_kind")[:1]),
            last_message_sender_id=Subquery(last_message.values("sender_id")[:1]),
        ).order_by(
            F("last_message_at").desc(nulls_last=True), "-created_at"
        )
    )

    # Ratings of every other participant in a single query.
    other_ids = [conversation.other_participant(me).pk for conversation in conversations]
    ratings = {
        row["rated_user"]: row
        for row in UserRating.objects.filter(
            rated_user__in=other_ids
        ).values("rated_user").annotate(
            average=Avg("score"), count=Count("id")
        )
    }

    unread_ids = set(unread_conversations(me).values_list("pk", flat=True))

    for conversation in conversations:
        conversation.is_unread = conversation.pk in unread_ids
        other_user = conversation.other_participant(me)
        rating = ratings.get(other_user.pk)

        conversation.other_user = other_user
        conversation.rating_count = rating["count"] if rating else 0
        conversation.average_rating = rating["average"] if rating else None

    return render(
        request,
        "messaging/inbox.html",
        {"conversations": conversations}
    )


@login_required
def chat(request, conversation_id):

    conversation = get_object_or_404(
        _user_conversations(request.user).select_related("person1", "person2"),
        id=conversation_id
    )
    other_user = conversation.other_participant(request.user)

    if request.method == "POST":

        if not other_user.is_active:
            messages.error(request, _("Ce membre n'est plus actif : vous ne pouvez plus lui écrire."))
            return redirect("chat", conversation_id=conversation.id)

        cleaned = _clean_message(request)

        if cleaned:
            message = _create_message(conversation, request.user, cleaned)

            Conversation.objects.filter(pk=conversation.pk).update(
                person1_deleted=False,
                person2_deleted=False
            )
            conversation.mark_read_by(request.user)
            notify_new_message(request, conversation, message)

        return redirect("chat", conversation_id=conversation.id)


    # Opening the conversation clears its unread state for this member.
    conversation.mark_read_by(request.user)
    chat_messages = conversation.messages.select_related("sender")

    # Check whether the current user has already rated them
    has_rated_other_user = UserRating.objects.filter(
        rater=request.user,
        rated_user=other_user
    ).exists()

    return render(
        request,
        "messaging/conversation.html",
        {
            "conversation": conversation,
            "chat_messages": chat_messages,
            "other_user": other_user,
            "has_rated_other_user": has_rated_other_user,
            "can_rate": conversation.both_participants_have_written(),
            "message_max_length": MESSAGE_MAX_LENGTH,
            "attachment_accept": ACCEPT,
        }
    )


@login_required
def start_conversation(request, user_id):
    """
    Open the conversation with a member. Nothing is stored until the first
    message is sent, so visiting this page never creates an empty conversation.
    """
    User = get_user_model()

    other_user = get_object_or_404(User, id=user_id, is_active=True)

    # Prevent users from contacting themselves
    if other_user == request.user:
        return redirect("home")

    conversation = Conversation.between(request.user, other_user)

    if conversation is not None:
        conversation.restore_for(request.user)
        if request.method != "POST":
            return redirect("chat", conversation_id=conversation.id)

    if request.method == "POST":
        cleaned = _clean_message(request)

        if cleaned is None:
            return redirect("start_conversation", user_id=other_user.id)

        if conversation is None and ratelimit.hit(
            "new-conversation", request.user.pk, limit=20, window_seconds=86400
        ):
            messages.error(
                request,
                _("Vous avez démarré beaucoup de conversations aujourd'hui. Réessayez demain.")
            )
            return redirect("start_conversation", user_id=other_user.id)

        with transaction.atomic():
            conversation, _ = Conversation.get_or_create_between(request.user, other_user)
            message = _create_message(conversation, request.user, cleaned)
            Conversation.objects.filter(pk=conversation.pk).update(
                person1_deleted=False,
                person2_deleted=False
            )
            conversation.mark_read_by(request.user)

        notify_new_message(request, conversation, message)
        return redirect("chat", conversation_id=conversation.id)

    # First contact: show an empty conversation with a message box.
    return render(
        request,
        "messaging/conversation.html",
        {
            "conversation": None,
            "chat_messages": [],
            "other_user": other_user,
            "has_rated_other_user": False,
            "can_rate": False,
            "message_max_length": MESSAGE_MAX_LENGTH,
            "attachment_accept": ACCEPT,
        }
    )


@login_required
def delete_conversation(request, conversation_id):

    if request.method == "POST":

        conversation = get_object_or_404(
            _user_conversations(request.user),
            id=conversation_id
        )

        if request.user == conversation.person1:
            conversation.person1_deleted = True

        else:
            conversation.person2_deleted = True

        conversation.save()

        messages.success(request, _("La conversation a été retirée de votre boîte de réception."))

    return redirect("inbox")



@login_required
def report_user(request, user_id):

    User = get_user_model()
    reported_user = get_object_or_404(User, id=user_id)

    # Prevent users from reporting themselves
    if reported_user == request.user:
        messages.error(request, _("Vous ne pouvez pas signaler votre propre compte."))
        return redirect("inbox")

    # Check whether this user has already been reported by the current user
    already_reported = UserReport.objects.filter(
        reporter=request.user,
        reported_user=reported_user
    ).exists()

    if already_reported:
        messages.info(request, _("Vous avez déjà signalé cet utilisateur."))
        return redirect("inbox")

    if request.method == "POST":

        reason = request.POST.get("reason")
        description = request.POST.get("description", "").strip()

        valid_reasons = dict(UserReport.REASON_CHOICES)

        # Validate the selected reason
        if reason not in valid_reasons:
            return render(request, "messaging/report_user.html", {
                "reported_user": reported_user,
                "reasons": UserReport.REASON_CHOICES,
                "error_message": _("Veuillez sélectionner un motif valide."),
                "description": description,
            })

        # Validate description length
        if len(description) > 1000:
            return render(request, "messaging/report_user.html", {
                "reported_user": reported_user,
                "reasons": UserReport.REASON_CHOICES,
                "error_message": _("Votre description ne peut pas dépasser 1000 caractères."),
                "selected_reason": reason,
                "description": description,
            })

        # Save the report
        try:
            UserReport.objects.create(
                reporter=request.user,
                reported_user=reported_user,
                reason=reason,
                description=description
            )

        except IntegrityError:
            messages.info(request, _("Vous avez déjà signalé cet utilisateur."))
            return redirect("inbox")

        messages.success(request, _("Votre signalement a bien été envoyé."))
        return redirect("inbox")

    return render(request, "messaging/report_user.html", {
        "reported_user": reported_user,
                "reasons": UserReport.REASON_CHOICES,
    })


@login_required
def rate_user(request, conversation_id):

    # Verify that the current user belongs to this conversation
    conversation = get_object_or_404(
        _user_conversations(request.user),
        id=conversation_id
    )

    # Identify the person being rated
    rated_user = conversation.other_participant(request.user)

    # A rating must come from a real exchange, not just an opened conversation.
    if not conversation.both_participants_have_written():
        messages.info(
            request,
            _("Vous pourrez laisser un avis une fois que vous aurez tous les deux échangé des messages.")
        )
        return redirect("chat", conversation_id=conversation.id)

    # Prevent a second rating
    already_rated = UserRating.objects.filter(
        rater=request.user,
        rated_user=rated_user
    ).exists()

    if already_rated:
        messages.info(
            request,
            _("Vous avez déjà laissé un avis sur cet utilisateur.")
        )
        return redirect("chat", conversation_id=conversation.id)

    form = UserRatingForm(request.POST or None)

    if request.method == "POST" and form.is_valid():

        rating = form.save(commit=False)
        rating.rater = request.user
        rating.rated_user = rated_user
        rating.conversation = conversation

        try:
            rating.save()

        except IntegrityError:
            messages.info(
                request,
                _("Vous avez déjà laissé un avis sur cet utilisateur.")
            )
            return redirect("chat", conversation_id=conversation.id)

        messages.success(
            request,
            _("Votre avis a bien été envoyé. Merci !")
        )

        return redirect("chat", conversation_id=conversation.id)

    return render(
        request,
        "messaging/rate_user.html",
        {
            "form": form,
            "conversation": conversation,
            "rated_user": rated_user,
        }
    )


@login_required
@require_GET
def message_attachment(request, message_id):
    """A file sent in a conversation, only for the two people in it."""
    message = get_object_or_404(
        Message.objects.select_related("conversation"),
        pk=message_id,
        conversation__in=_user_conversations(request.user),
    )
    if not message.attachment:
        raise Http404
    ext = message.attachment.name.rsplit(".", 1)[-1].lower()
    try:
        handle = message.attachment.open("rb")
    except FileNotFoundError:
        raise Http404
    response = FileResponse(handle, content_type=CONTENT_TYPES.get(ext, "application/octet-stream"),
                            filename=message.attachment_name or f"fichier.{ext}")
    response["Cache-Control"] = "private, max-age=3600"
    response["X-Content-Type-Options"] = "nosniff"
    return response
