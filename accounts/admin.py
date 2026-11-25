from django.contrib import admin

from .models import Account, UserRating


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = ("user", "tel", "email_verified_at")
    search_fields = ("user__username", "user__email")


@admin.register(UserRating)
class UserRatingAdmin(admin.ModelAdmin):
    list_display = ("rater", "rated_user", "score", "created_at")
    search_fields = ("rater__username", "rated_user__username", "comment")
