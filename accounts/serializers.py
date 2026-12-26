import hashlib

from django.core import exceptions
from django.contrib.auth import get_user_model

from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from rest_framework_simplejwt.tokens import RefreshToken, UntypedToken
from rest_framework_simplejwt.exceptions import TokenError

from locations.models import City
from weather.serializers import WeatherCitySerializer


from .models import CustomUser, Profile

User = get_user_model()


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
                {"details": "passwords do not match honey,\
                                please be my guest and try again"}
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
        """Validate that the refresh token belongs to the authenticated user.

        Args:
            attrs: Input data containing the refresh token.

        Raises:
            serializers.ValidationError: If the token is invalid or belongs to
                a different account.

        Returns:
            The validated input data.
        """
        try:
            self.token = RefreshToken(attrs["refresh"])
        except TokenError:
            raise serializers.ValidationError(
                {"refresh": "Invalid or expired refresh token."}
            )

        request = self.context.get("request")
        if request is None or str(self.token.get("user_id")) != str(request.user.pk):
            raise serializers.ValidationError(
                {"refresh": "Invalid or expired refresh token."}
            )

        return attrs

    def save(self, **kwargs):
        """Blacklist the validated refresh token.

        Raises:
            serializers.ValidationError: If the token is invalid, expired, or
                cannot be blacklisted.
        """
        try:
            self.token.blacklist()
        except TokenError:
            raise serializers.ValidationError(
                {"refresh": "Invalid or expired refresh token."}
            )


class ChangePasswordSerializer(serializers.Serializer):
    """Validate and change the password of the authenticated user.

    Password fields are write-only. The new password must match its
    confirmation and satisfy both the field pattern and Django validators.
    """

    old_password = serializers.CharField(write_only=True, required=True)
    new_password = serializers.RegexField(
        regex=r"^(?=.*[A-Z])(?=.*\d)(?=.*[@$!%*?&_\-])[A-Za-z\d@$!%*?&_\-]{6,}$",
        error_messages={"invalid": "Password must be at least 6 characters\
                        long with at least one uppercase letter,\
                        one number, and one symbol."},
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

    def validate(self, attrs):
        """Check confirmation and apply Django's password validators.

        Args:
            attrs: The submitted current and new password fields.

        Raises:
            serializers.ValidationError: If the new passwords differ or the
                new password fails Django's configured validators.

        Returns:
            The validated password attrs.
        """
        if attrs["new_password"] != attrs["new_password1"]:
            raise serializers.ValidationError(
                {"new_password": "New passwords do not match."}
            )

        try:
            validate_password(attrs["new_password"], self.context["request"].user)
        except exceptions.ValidationError as e:
            raise serializers.ValidationError({"new_password": list(e.messages)})

        return attrs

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


class ResetPasswordConfirmSerializer(serializers.Serializer):
    """Validate a reset token and set a new password for its account.

    The reset token is supplied through serializer context by the confirmation
    view. It must be signed, unexpired, intended for password reset, and tied
    to the user's current password hash.
    """

    new_password = serializers.RegexField(
        regex=r"^(?=.*[A-Z])(?=.*\d)(?=.*[@$!%*?&_\-])[A-Za-z\d@$!%*?&_\-]{6,}$",
        error_messages={"invalid": "Password must be at least 6 characters\
                long with at least one uppercase letter,\
                    one number, and one symbol."},
        write_only=True,
        required=True,
    )
    confirm_password = serializers.CharField(write_only=True, required=True)

    def validate(self, attrs):
        """Validate password confirmation, strength, and reset-token claims.

        Args:
            attrs: Submitted new password and confirmation values.

        Raises:
            serializers.ValidationError: If the passwords do not match, the
                new password fails configured validators, or the token is
                invalid, expired, used, or references no account.

        Returns:
            Validated data including the account associated with the token.
        """
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError(
                {"confirm_password": "confirm password do not\
                                        match to New passwords darling,\
                                        are you paying attention."}
            )

        new_password = attrs.get("new_password")

        try:
            validate_password(new_password)
        except exceptions.ValidationError as e:
            raise serializers.ValidationError({"new_password": list(e.messages)})

        token = self.context.get("token")

        try:
            validate_token = UntypedToken(token)

            if validate_token.get("token_type") != "password_reset":
                raise serializers.ValidationError({"token": "Invalid token type."})

            user_id = validate_token["user_id"]
            user = User.objects.get(id=user_id)

            current_hash_snippet = hashlib.sha256(
                user.password.encode("utf-8")
            ).hexdigest()[:8]
            if validate_token["pwd_hash"] != current_hash_snippet:
                raise serializers.ValidationError(
                    {"token": "This reset link has already been used or is expired."}
                )

            attrs["user"] = user

        except (TokenError, KeyError, User.DoesNotExist):
            raise serializers.ValidationError(
                {"token": "Token is invalid or expired, sorry dearest."}
            )

        return attrs

    def save(self, **kwargs):
        """Hash and save the new password for the token's account.

        Returns:
            The user whose password was reset.

        Raises:
            serializers.ValidationError: If validation did not attach a user.
        """
        user = self.validated_data.get("user")
        if not user:
            raise serializers.ValidationError({"details": "User does not exist."})

        user.set_password(self.validated_data["new_password"])
        user.save()
        return user


class SendActivationSerializer(serializers.Serializer):
    """Ensure the authenticated account still needs email verification."""

    def validate(self, attrs):
        """Reject activation-email requests for already verified accounts.

        Args:
            attrs: Empty input data for the activation-email request.

        Raises:
            serializers.ValidationError: If the request user is already verified.

        Returns:
            The validated input data.
        """
        user = self.context.get("request").user

        if user.is_verified:
            raise serializers.ValidationError(
                {"details": "This user is already verified, honey."}
            )

        return attrs


class ProfileSerializer(serializers.ModelSerializer):
    """Read and update the authenticated user's profile and weather preferences."""
    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.EmailField(source="user.email", required=False)
    first_name = serializers.CharField(
        source="user.first_name", required=False, allow_blank=True, max_length=150
    )
    last_name = serializers.CharField(
        source="user.last_name", required=False, allow_blank=True, max_length=150
    )
    is_verified = serializers.BooleanField(source="user.is_verified", read_only=True)

    city = serializers.PrimaryKeyRelatedField(
        queryset=City.objects.all(),
        required=False,
        allow_null=True
    )
    city_detail = WeatherCitySerializer(source="city", read_only=True)

    class Meta:
        model = Profile
        fields = [
            "user",
            "username",
            "email",
            "first_name",
            "last_name",
            "is_verified",
            "city",
            "city_detail",
            "email_weather_updates",
            "preferred_units",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "user",
            "username",
            "is_verified",
            "city_detail",
            "created_at",
            "updated_at",
        ]

    def validate_email(self, value):
        normalized = value.strip().lower()
        user = self.instance.user
        exists = (
            User.objects.filter(email__iexact=normalized).exclude(pk=user.pk).exists()
        )
        if exists:
            raise serializers.ValidationError("This email address is already in use.")

        return normalized

    def update(self, instance, validated_data):
        user_data = validated_data.pop("user", {})
        user = instance.user
        user_fields_to_update = []

        if "first_name" in user_data:
            user.first_name = user_data["first_name"]
            user_fields_to_update.append("first_name")

        if "last_name" in user_data:
            user.last_name = user_data["last_name"]
            user_fields_to_update.append("last_name")

        email_changed = False
        if "email" in user_data and user_data["email"] != user.email.lower():
            user.email = user_data["email"]
            user.is_verified = False
            user_fields_to_update.extend(["email", "is_verified"])
            email_changed = True

        if user_fields_to_update:
            user.save(update_fields=user_fields_to_update)

        profile = super().update(instance, validated_data)
        self.context["email_changed"] = email_changed
        self.context["user"] = user
        return profile
