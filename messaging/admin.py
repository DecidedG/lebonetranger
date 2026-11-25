from django.contrib import admin

from .models import Conversation, Message, UserReport


@admin.register(UserReport)
class UserReportAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "reporter",
        "reported_user",
        "reason",
        "status",
        "created_at",
    )

    list_filter = (
        "status",
        "reason",
        "created_at",
    )

    search_fields = (
        "reporter__username",
        "reported_user__username",
        "description",
    )

    readonly_fields = ("created_at",)

    list_editable = ("status",)

    ordering = ("-created_at",)


class MessageInline(admin.TabularInline):
    model = Message
    fields = ("created_at", "sender", "content")
    readonly_fields = fields
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    """
    Read-only access for moderators checking a harassment or fraud report.
    Mention this access in the privacy policy.
    """

    list_display = ("id", "person1", "person2", "created_at")
    search_fields = ("person1__username", "person2__username")
    readonly_fields = ("person1", "person2", "created_at", "person1_deleted", "person2_deleted")
    inlines = [MessageInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
