import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from .models import UserRating
from .phone import build_phone

User = get_user_model()

PHONE_PATTERN = re.compile(r"^\+?[0-9 ().\-]{6,20}$")
PHONE_ERROR = _("Saisissez un numéro de téléphone valide, par exemple +33 6 12 34 56 78.")
DIAL_ERROR = _("Choisissez l’indicatif de votre pays.")
DIAL_OTHER_ERROR = _("Saisissez un indicatif valide, par exemple +44.")


class PhoneMixin:
    """A country calling code (menu, or 'Autre' + typed code) and the number itself."""

    phone_field = "number"

    def _clean_phone(self, cleaned):
        number = (cleaned.get(self.phone_field) or "").strip()
        if not number:
            return
        if len(re.sub(r"\D", "", number)) < 4:
            self.add_error(self.phone_field, PHONE_ERROR)
            return
        dial = (cleaned.get("dial") or "").strip()
        typed_code = number.startswith("+") or number.startswith("00")
        if not dial and not typed_code:
            self.add_error("dial", DIAL_ERROR)
            return
        if dial == "OTHER" and not typed_code and not (cleaned.get("dial_other") or "").strip():
            self.add_error("dial_other", DIAL_OTHER_ERROR)
            return
        phone = build_phone(dial, cleaned.get("dial_other"), number)
        if phone is None:
            self.add_error(self.phone_field, PHONE_ERROR)
        else:
            cleaned[self.phone_field] = phone


class RegisterForm(PhoneMixin, forms.Form):
    fname = forms.CharField(label=_("Prénom"), max_length=150)
    lname = forms.CharField(label=_("Nom"), max_length=150)
    username = forms.CharField(
        label=_("Nom d'utilisateur"),
        max_length=150,
        validators=[UnicodeUsernameValidator()],
    )
    # 254 is the length of the email column on the User model.
    email = forms.EmailField(label=_("Adresse e-mail"), max_length=254)
    dial = forms.CharField(label=_("Indicatif"), required=False, max_length=10)
    dial_other = forms.CharField(label=_("Indicatif"), required=False, max_length=6)
    number = forms.CharField(label=_("Téléphone"), max_length=30)
    password = forms.CharField(label=_("Mot de passe"), widget=forms.PasswordInput)

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError(_("Le nom d'utilisateur choisi existe déjà, veuillez en choisir un autre."))
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError(_("Il existe déjà un compte avec cet e-mail, veuillez vous connecter."))
        return email

    def clean(self):
        cleaned = super().clean()
        self._clean_phone(cleaned)
        password = cleaned.get("password")
        if password:
            candidate = User(
                username=cleaned.get("username", ""),
                email=cleaned.get("email", ""),
                first_name=cleaned.get("fname", ""),
                last_name=cleaned.get("lname", ""),
            )
            try:
                validate_password(password, candidate)
            except ValidationError as e:
                self.add_error("password", e)
        return cleaned


class ResendVerificationForm(forms.Form):
    email = forms.EmailField(label=_("Adresse e-mail"), max_length=254)


class AccountDetailsForm(PhoneMixin, forms.Form):
    """'Mon compte': the details a member can change themselves."""

    phone_field = "tel"

    first_name = forms.CharField(label=_("Prénom"), max_length=150)
    last_name = forms.CharField(label=_("Nom"), max_length=150)
    dial = forms.CharField(label=_("Indicatif"), required=False, max_length=10)
    dial_other = forms.CharField(label=_("Indicatif"), required=False, max_length=6)
    tel = forms.CharField(label=_("Téléphone / WhatsApp"), max_length=30)

    def clean(self):
        cleaned = super().clean()
        self._clean_phone(cleaned)
        return cleaned


class UserRatingForm(forms.ModelForm):

    score = forms.TypedChoiceField(
        choices=[
            (1, "1"),
            (2, "2"),
            (3, "3"),
            (4, "4"),
            (5, "5"),
        ],
        coerce=int,
        widget=forms.RadioSelect,
        label=_("Votre note")
    )

    class Meta:
        model = UserRating
        fields = ["score", "comment"]

        labels = {
            "comment": _("Votre commentaire (facultatif)"),
        }

        widgets = {
            "comment": forms.Textarea(
                attrs={
                    "rows": 5,
                    "maxlength": 1000,
                    "placeholder": _(
                        "Partagez votre expérience avec cet utilisateur..."
                    ),
                }
            ),
        }
