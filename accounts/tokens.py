from django.contrib.auth.tokens import PasswordResetTokenGenerator


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    # Separate salt so a verification token can never be confused with a
    # password-reset token.
    key_salt = "accounts.tokens.EmailVerificationTokenGenerator"

    def _make_hash_value(self, user, timestamp):
        # The password hash and email are secret or user-specific, so a token
        # cannot be forged from the user id alone even if SECRET_KEY leaks.
        # Including the verification date makes every link single-use: once
        # the email is verified, older links stop working, even if an
        # administrator later suspends the account.
        account = getattr(user, "account", None)
        verified_at = ""
        if account is not None and account.email_verified_at is not None:
            verified_at = account.email_verified_at.replace(microsecond=0, tzinfo=None)

        return f"{user.pk}{user.password}{user.email}{timestamp}{user.is_active}{verified_at}"


email_verification_token = EmailVerificationTokenGenerator()
