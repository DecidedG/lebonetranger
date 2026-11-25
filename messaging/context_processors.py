from .models import unread_conversations


def unread_conversation_count(request):
    """Number of conversations with unread messages, for the navbar badge."""
    if not request.user.is_authenticated:
        return {}

    cache = {}

    def count():
        # Computed once per page, and only when a template actually uses it.
        if "value" not in cache:
            cache["value"] = unread_conversations(request.user).count()
        return cache["value"]

    return {"unread_conversation_count": count}