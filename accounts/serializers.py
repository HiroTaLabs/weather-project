from django.core import exceptions
from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from rest_framework_simplejwt.tokens import RefreshToken

from .models import CustomUser


class SignUpSerializer(serializers.ModelSerializer):
    """Validate registration data and create a custom user account.

    The password confirmation field is write-only and is used only to ensure
    both submitted passwords match before the account is created.
    """

    password1 = serializers.CharField(write_only=True, required=True)

    class Meta:
        model = CustomUser
        fields = ("username", "email", "password", "password1")
        extra_kwargs = {
            "username": {"required": True},
            "email": {"required": True},
            "password": {"write_only": True, "required": True},
        }

    def validate(self, attrs):
        """Check password confirmation and configured Django password rules.

        Args:
            attrs: The validated input fields provided for registration.

        Raises:
            serializers.ValidationError: If the passwords do not match or the
                password fails Django's configured validators.

        Returns:
            The validated registration data.
        """
        if attrs.get("password") != attrs.get("password1"):
            raise serializers.ValidationError(
                {
                    "details": "passwords do not match honey, please be my guest and try again"
                }
            )

        try:
            validate_password(attrs.get("password"))
        except exceptions.ValidationError as e:
            raise serializers.ValidationError({"password": list(e.messages)})

        return attrs

    def create(self, validated_data):
        """Create the account through the custom user manager.

        Args:
            validated_data: Registration fields that passed validation.

        Returns:
            The newly created user. The password is hashed by the manager.
        """
        validated_data.pop("password1", None)

        return CustomUser.objects.create_user(**validated_data)


class LogoutSerializer(serializers.Serializer):
    """Validate a refresh token and blacklist it to log out the user."""

    refresh = serializers.CharField(required=True)

    def validate(self, attrs):
        """Store the submitted refresh token for the save operation.

        Args:
            attrs: Input data containing the refresh token.

        Returns:
            The validated input data.
        """
        self.token = attrs.get("refresh")
        return attrs

    def save(self, **kwargs):
        """Blacklist the validated refresh token.

        Raises:
            serializers.ValidationError: If the token is invalid, expired, or
                cannot be blacklisted.
        """
        try:
            refresh_token = RefreshToken(self.token)
            refresh_token.blacklist()
        except Exception as e:
            raise serializers.ValidationError({"error": "Invalid or expired token."})


class ChangePasswordSerializer(serializers.Serializer):
    """Validate and change the password of the authenticated user.

    Password fields are write-only. The new password must match its
    confirmation and satisfy both the field pattern and Django validators.
    """

    old_password = serializers.CharField(write_only=True, required=True)
    new_password = serializers.RegexField(
        regex=r"^(?=.*[A-Z])(?=.*\d)(?=.*[@$!%*?&])[A-Za-z\d@$!%*?&]{6,}$",
        error_messages={
            "invalid": "Password must be at least 6 characters long with at least one uppercase letter, one number, and one symbol."
        },
        write_only=True,
        required=True,
    )
    new_password1 = serializers.CharField(write_only=True, required=True)

    def validate_old_password(self, value):
        """Verify the submitted current password against the request user.

        Args:
            value: The current password supplied by the user.

        Raises:
            serializers.ValidationError: If the current password is incorrect.

        Returns:
            The verified current password.
        """
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError(
                {"old_password": "Old password is not correct."}
            )
        return value

    def validate(self, data):
        """Check confirmation and apply Django's password validators.

        Args:
            data: The submitted current and new password fields.

        Raises:
            serializers.ValidationError: If the new passwords differ or the
                new password fails Django's configured validators.

        Returns:
            The validated password data.
        """
        if data["new_password"] != data["new_password1"]:
            raise serializers.ValidationError(
                {"new_password": "New passwords do not match."}
            )

        try:
            validate_password(data["new_password"], self.context["request"].user)
        except exceptions.ValidationError as e:
            raise serializers.ValidationError({"new_password": list(e.messages)})

        return data

    def save(self, **kwargs):
        """Hash and save the new password for the authenticated user.

        Returns:
            The user whose password was changed.
        """
        user = self.context["request"].user
        user.set_password(self.validated_data["new_password"])
        user.save()
        return user

class ResetPasswordserializer(serializers.Serializer):
    """Validate the email address submitted to request a password reset."""

    email = serializers.EmailField(required=True)
        
        
