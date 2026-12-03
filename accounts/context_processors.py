from django.conf import settings
from django.utils.translation import gettext as _


def social_links(request):
    """Links to the site's social accounts, for the footer."""
    return {"instagram_url": settings.INSTAGRAM_URL}


def ui_strings(request):
    """Translated texts used by the site's JavaScript (read from a JSON tag in base.html)."""

    def strings():
        return {
            "required": _("Ce champ est obligatoire."),
            "email": _("Veuillez saisir une adresse e-mail valide."),
            "number": _("Veuillez saisir un nombre valide."),
            "showPassword": _("Afficher le mot de passe"),
            "hidePassword": _("Masquer le mot de passe"),
            "noAirport": _("Aucun aéroport trouvé — vous pouvez garder votre saisie."),
            "airportList": _("Afficher la liste des aéroports"),
            "mb": _("Mo"),
            "kb": _("Ko"),
        }

    return {"ui_strings": strings}
