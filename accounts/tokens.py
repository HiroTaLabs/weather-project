import hashlib
from datetime import timedelta

from rest_framework_simplejwt import tokens


class PasswordResetToken(tokens.Token):
    """Represent a short-lived token for a password-reset flow.

    The token includes a fingerprint of the user's current encoded password,
    allowing a confirmation endpoint to reject it after the password changes.
    """

    token_type = "password_reset"
    lifetime = timedelta(minutes=15)

    @classmethod
    def for_user(cls, user):
        """Create a reset token tied to the user's current password hash.

        Args:
            user: The account for which the reset token is generated.

        Returns:
            A signed password-reset token with a ``pwd_hash`` claim.
        """
        token = super().for_user(user)
        password_hash_snippet = hashlib.sha256(user.password.encode()).hexdigest()[:8]
        token["pwd_hash"] = password_hash_snippet

        return token
    
class SendActivationToken(tokens.Token):
    """Represent a short-lived token used to verify an email address."""

    token_type = "email_activation"
    lifetime = timedelta(minutes=15)