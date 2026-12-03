from django.urls import path
from django.views.generic import RedirectView

from . import views

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="home", permanent=False), name="root"),
    path("travel/", views.travel, name="travel"),
    path("send/", views.send, name="send"),
    path("offres/", views.offres, name="offres"),
    path("demandes/", views.demandes, name="demandes"),

    path("offres/edit/<int:offer_id>/", views.edit_offer, name="edit_offer"),
    path("offres/delete/<int:offer_id>/", views.delete_offer, name="delete_offer"),
    path("demandes/edit/<int:request_id>/", views.edit_request, name="edit_request"),
    path("demandes/delete/<int:request_id>/", views.delete_request, name="delete_request"),
    path("mes-annonces/", views.my_listings, name="my_listings"),
    path("offres/<int:post_id>/signaler/",views.report_post,{"post_type": "offer"},name="report_offer"),
    path("demandes/<int:post_id>/signaler/",views.report_post,{"post_type": "request"},name="report_request"),
    path("elderly/<int:post_id>/signaler/",views.report_post,{"post_type": "elderly"},name="report_elderly_request"),
    path("elderly/<int:request_id>/edit/",views.edit_elderly_request,name="edit_elderly_request"),
    path("elderly/<int:request_id>/delete/",views.delete_elderly_request,name="delete_elderly_request"),
    path("alertes/creer/", views.create_alert, name="create_alert"),
    path("alertes/<int:alert_id>/supprimer/", views.delete_alert, name="delete_alert"),
    path("annonces/<str:post_type>/<int:post_id>/",views.announcement_detail,name="announcement_detail"),
    path("services/", views.services, name="services"),
    path("services/publier/", views.service_new, name="service_new"),
    path("services/<int:service_id>/modifier/", views.service_edit, name="service_edit"),
    path("services/<int:service_id>/supprimer/", views.service_delete, name="service_delete"),
    path("services/<int:post_id>/signaler/", views.report_post, {"post_type": "service"}, name="report_service"),
    path("billets/", views.tickets, name="tickets"),
    path("billets/publier/", views.ticket_new, name="ticket_new"),
    path("billets/<int:ticket_id>/modifier/", views.ticket_edit, name="ticket_edit"),
    path("billets/<int:ticket_id>/supprimer/", views.ticket_delete, name="ticket_delete"),
    path("billets/<int:post_id>/signaler/", views.report_post, {"post_type": "ticket"}, name="report_ticket"),

]
