from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailBackend(ModelBackend):

    def authenticate(self, request, email=None, password=None, **kwargs):
        if email is None or password is None:
            return None
        UserModel = get_user_model()
        user = UserModel.objects.filter(email__iexact=email.strip()).first()
        if user is None:
            UserModel().set_password(password)  # keeps timing similar, hides which emails exist
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None