from django.urls import path

from . import views

urlpatterns = [
    path("fichier/<int:message_id>/", views.message_attachment, name="message_attachment"),
    path("", views.inbox, name="inbox"),
    path("<int:conversation_id>/", views.chat, name="chat"),
    path("contact/<int:user_id>/", views.start_conversation, name="start_conversation"),
    path("delete/<int:conversation_id>/", views.delete_conversation, name="delete_conversation"),
    path("report-user/<int:user_id>/", views.report_user, name="report_user"),
    path("rate/<int:conversation_id>/",views.rate_user,name="rate_user"),
]
