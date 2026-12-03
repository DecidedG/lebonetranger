from django import template
from django.templatetags.static import static
from django.utils.html import format_html, json_script

from posts.airports import airport_choices

register = template.Library()


@register.simple_tag
def airport_picker_assets():
    """The airport list as JSON plus the picker's stylesheet and script.

    Put it once on any page whose inputs carry ``data-airport-picker``.
    """
    return format_html(
        '{}<link rel="stylesheet" href="{}"><script src="{}" defer></script>',
        json_script(airport_choices(), "airport-data"),
        static("posts/airport-picker.css"),
        static("posts/airport-picker.js"),
    )


@register.simple_tag
def french_cities_datalist():
    """Suggestions of French cities (the browser's own list) for inputs with list="fr-cities"."""
    from django.utils.html import format_html_join
    from django.utils.safestring import mark_safe

    from posts.cities import FRENCH_CITIES

    options = format_html_join("", '<option value="{}">', ((city,) for city in FRENCH_CITIES))
    return mark_safe('<datalist id="fr-cities">' + options + "</datalist>")
