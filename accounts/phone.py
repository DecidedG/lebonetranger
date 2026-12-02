"""Phone numbers: a country calling code chosen from a list, then the number.

Stored as "+961 3123456": the code, a space, the national digits (without the
leading 0 that is only dialled inside the country, except in Italy).
"""

import re
import unicodedata

from django.utils.translation import get_language

# (country, calling code, French name, English name). Lebanon and France come
# first; the rest are the countries where the diaspora mostly lives.
COUNTRIES = [
    ("LB", "+961", "Liban", "Lebanon"),
    ("FR", "+33", "France", "France"),
    ("ZA", "+27", "Afrique du Sud", "South Africa"),
    ("DZ", "+213", "Algérie", "Algeria"),
    ("DE", "+49", "Allemagne", "Germany"),
    ("AO", "+244", "Angola", "Angola"),
    ("SA", "+966", "Arabie saoudite", "Saudi Arabia"),
    ("AR", "+54", "Argentine", "Argentina"),
    ("AM", "+374", "Arménie", "Armenia"),
    ("AU", "+61", "Australie", "Australia"),
    ("AT", "+43", "Autriche", "Austria"),
    ("BH", "+973", "Bahreïn", "Bahrain"),
    ("BE", "+32", "Belgique", "Belgium"),
    ("BJ", "+229", "Bénin", "Benin"),
    ("BR", "+55", "Brésil", "Brazil"),
    ("BF", "+226", "Burkina Faso", "Burkina Faso"),
    ("CM", "+237", "Cameroun", "Cameroon"),
    ("CA", "+1", "Canada", "Canada"),
    ("CL", "+56", "Chili", "Chile"),
    ("CY", "+357", "Chypre", "Cyprus"),
    ("CO", "+57", "Colombie", "Colombia"),
    ("CG", "+242", "Congo", "Congo"),
    ("CD", "+243", "Congo (RD)", "Congo (DR)"),
    ("CI", "+225", "Côte d'Ivoire", "Ivory Coast"),
    ("DK", "+45", "Danemark", "Denmark"),
    ("EG", "+20", "Égypte", "Egypt"),
    ("AE", "+971", "Émirats arabes unis", "United Arab Emirates"),
    ("EC", "+593", "Équateur", "Ecuador"),
    ("ES", "+34", "Espagne", "Spain"),
    ("US", "+1", "États-Unis", "United States"),
    ("GA", "+241", "Gabon", "Gabon"),
    ("GH", "+233", "Ghana", "Ghana"),
    ("GR", "+30", "Grèce", "Greece"),
    ("GN", "+224", "Guinée", "Guinea"),
    ("IQ", "+964", "Irak", "Iraq"),
    ("IE", "+353", "Irlande", "Ireland"),
    ("IT", "+39", "Italie", "Italy"),
    ("JO", "+962", "Jordanie", "Jordan"),
    ("KW", "+965", "Koweït", "Kuwait"),
    ("LR", "+231", "Liberia", "Liberia"),
    ("LU", "+352", "Luxembourg", "Luxembourg"),
    ("ML", "+223", "Mali", "Mali"),
    ("MA", "+212", "Maroc", "Morocco"),
    ("MX", "+52", "Mexique", "Mexico"),
    ("MC", "+377", "Monaco", "Monaco"),
    ("NG", "+234", "Nigeria", "Nigeria"),
    ("NO", "+47", "Norvège", "Norway"),
    ("NZ", "+64", "Nouvelle-Zélande", "New Zealand"),
    ("OM", "+968", "Oman", "Oman"),
    ("PY", "+595", "Paraguay", "Paraguay"),
    ("NL", "+31", "Pays-Bas", "Netherlands"),
    ("PT", "+351", "Portugal", "Portugal"),
    ("QA", "+974", "Qatar", "Qatar"),
    ("GB", "+44", "Royaume-Uni", "United Kingdom"),
    ("RU", "+7", "Russie", "Russia"),
    ("SN", "+221", "Sénégal", "Senegal"),
    ("SL", "+232", "Sierra Leone", "Sierra Leone"),
    ("SE", "+46", "Suède", "Sweden"),
    ("CH", "+41", "Suisse", "Switzerland"),
    ("SY", "+963", "Syrie", "Syria"),
    ("TG", "+228", "Togo", "Togo"),
    ("TN", "+216", "Tunisie", "Tunisia"),
    ("TR", "+90", "Turquie", "Turkey"),
    ("UY", "+598", "Uruguay", "Uruguay"),
    ("VE", "+58", "Venezuela", "Venezuela"),
]
OTHER = "OTHER"
TOP = ("LB", "FR")
CODE_BY_COUNTRY = {c: code for c, code, _fr, _en in COUNTRIES}
# Italy keeps its leading 0 after the country code.
KEEP_LEADING_ZERO = {"+39"}

DIAL_CODE_PATTERN = re.compile(r"^\+?[1-9][0-9]{0,3}$")


def _plain(text):
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn").lower()


def dial_options():
    """[(value, label), ...] in the page's language: Lebanon, France, then A to Z, then 'Other'."""
    english = (get_language() or "fr").startswith("en")
    rows = [(c, code, en if english else fr) for c, code, fr, en in COUNTRIES]
    top = [r for r in rows if r[0] in TOP]
    rest = sorted((r for r in rows if r[0] not in TOP), key=lambda r: _plain(r[2]))
    return [(c, f"{name} ({code})") for c, code, name in top + rest]


def digits(text):
    return re.sub(r"\D", "", text or "")


def build_phone(country, other_code, number):
    """Return the stored phone, or None if it is not a valid number.

    A number typed with its own "+code" is accepted as it is, whatever the menu says.
    """
    number = (number or "").strip()
    if number.startswith("+") or number.startswith("00"):
        return split_and_join(number)
    if country == OTHER:
        if not DIAL_CODE_PATTERN.match((other_code or "").strip()):
            return None
        code = "+" + digits(other_code)
    else:
        code = CODE_BY_COUNTRY.get(country)
        if not code:
            return None
    national = digits(number)
    if national.startswith("0") and code not in KEEP_LEADING_ZERO:
        national = national[1:]
    if not 4 <= len(national) <= 14 or len(digits(code) + national) > 15:
        return None
    return f"{code} {national}"


def split_and_join(full):
    """'+33 6 12 34 56 78' or '0033 6…' -> '+33 612345678' when the code is known."""
    all_digits = digits(full)
    if full.strip().startswith("00"):
        all_digits = all_digits[2:]
    country, national = split_phone("+" + all_digits)
    if country and country != OTHER:
        return build_phone(country, "", national)
    if 6 <= len(all_digits) <= 15:
        return "+" + all_digits
    return None


def split_phone(stored):
    """'+961 3123456' -> ('LB', '3123456'), for pre-filling the form.

    Unknown codes give (OTHER, the full number); numbers without a code give ('', the number).
    """
    stored = (stored or "").strip()
    if not stored.startswith("+"):
        return "", stored
    head, _, rest = stored.partition(" ")
    if rest:
        for c, code, _fr, _en in COUNTRIES:
            if code == head:
                return c, rest
    all_digits = digits(stored)
    for c, code, _fr, _en in sorted(COUNTRIES, key=lambda r: -len(r[1])):
        if all_digits.startswith(digits(code)):
            return c, all_digits[len(digits(code)):]
    return OTHER, stored
