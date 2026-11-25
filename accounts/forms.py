import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError

from .models import UserRating

User = get_user_model()

PHONE_PATTERN = re.compile(r"^\+?[0-9 ().\-]{6,20}$")


class RegisterForm(forms.Form):
    fname = forms.CharField(label="Prénom", max_length=150)
    lname = forms.CharField(label="Nom", max_length=150)
    username = forms.CharField(
        label="Nom d'utilisateur",
        max_length=150,
        validators=[UnicodeUsernameValidator()],
    )
    # 254 is the length of the email column on the User model.
    email = forms.EmailField(label="Adresse e-mail", max_length=254)
    number = forms.CharField(label="Téléphone", max_length=20)
    password = forms.CharField(label="Mot de passe", widget=forms.PasswordInput)

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("Le nom d'utilisateur choisi existe déjà, veuillez en choisir un autre.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("Il existe déjà un compte avec cet e-mail, veuillez vous connecter.")
        return email

    def clean_number(self):
        number = self.cleaned_data["number"].strip()
        if not PHONE_PATTERN.match(number):
            raise ValidationError("Saisissez un numéro de téléphone valide, par exemple +33 6 12 34 56 78.")
        return number

    def clean(self):
        cleaned = super().clean()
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
    email = forms.EmailField(label="Adresse e-mail", max_length=254)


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
        label="Votre note"
    )

    class Meta:
        model = UserRating
        fields = ["score", "comment"]

        labels = {
            "comment": "Votre commentaire (facultatif)",
        }

        widgets = {
            "comment": forms.Textarea(
                attrs={
                    "rows": 5,
                    "maxlength": 1000,
                    "placeholder": (
                        "Partagez votre expérience avec cet utilisateur..."
                    ),
                }
            ),
        }
