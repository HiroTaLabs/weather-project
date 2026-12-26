import hashlib

from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.urls import reverse
from django.conf import settings

from rest_framework.views import APIView
from rest_framework import generics
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from rest_framework_simplejwt import tokens
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)

from .serializers import (
    ChangePasswordSerializer,
    ResetPasswordserializer,
    SignUpSerializer,
    LogoutSerializer,
    ResetPasswordConfirmSerializer,
    SendActivationSerializer,
    ProfileSerializer,
)

from .models import Profile
from .tokens import PasswordResetToken, SendActivationToken

from .throttles import (
    ActivationConfirmIPThrottle,
    ActivationEmailByIPThrottle,
    ActivationEmailThrottle,
    LoginIdentifierThrottle,
    LoginIPThrottle,
    PasswordChangeIPThrottle,
    PasswordChangeUserThrottle,
    PasswordResetConfirmIPThrottle,
    PasswordResetIPThrottle,
    PasswordResetThrottle,
    SignUpThrottle,
)

User = get_user_model()


class LoginApiView(TokenObtainPairView):
    """Obtain a JWT pair with per-IP and per-identifier rate limits."""

    throttle_classes = [LoginIPThrottle, LoginIdentifierThrottle]


class SignUpApiView(APIView):
    """Register a user and return an access and refresh token pair.

    Registration is public. Request data is validated by ``SignUpSerializer``;
    invalid input receives the standard DRF validation response.
    """

    permission_classes = [AllowAny]
    serializer_class = SignUpSerializer
    throttle_classes = [SignUpThrottle]

    def post(self, request, *args, **kwargs):
        """Create a user from the submitted registration data.

        Args:
            request: The HTTP request containing the registration fields.
            *args: Additional positional arguments passed by Django REST Framework.
            **kwargs: Additional keyword arguments passed by Django REST Framework.

        Returns:
            A 201 response containing the serialized user and JWT tokens.
        """
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = tokens.RefreshToken.for_user(user)
        return Response(
            {
                "message": "User created successfully",
                "our dear user": serializer.data,
                "tokens": {
                    "refresh": str(refresh),
                    "access": str(refresh.access_token),
                },
            },
            status=status.HTTP_201_CREATED,
        )


class LogoutApiView(APIView):
    """Log out an authenticated user by blacklisting a refresh token."""

    permission_classes = [IsAuthenticated]
    serializer_class = LogoutSerializer

    def post(self, request, *args, **kwargs):
        """Validate and blacklist the submitted refresh token.

        Args:
            request: An authenticated request containing a refresh token.
            *args: Additional positional arguments passed by Django REST Framework.
            **kwargs: Additional keyword arguments passed by Django REST Framework.

        Returns:
            A 205 response when logout succeeds, or a 400 response if
            blacklisting fails. Authentication failures are handled by DRF.
        """
        serializer = self.serializer_class(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        try:
            serializer.save()

            return Response(
                {"message": "User logged out successfully"},
                status=status.HTTP_205_RESET_CONTENT,
            )
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ChangePasswordApiView(APIView):
    """Change the password of the currently authenticated user."""

    serializer_class = ChangePasswordSerializer
    permission_classes = [IsAuthenticated]
    throttle_classes = [PasswordChangeIPThrottle, PasswordChangeUserThrottle]

    def post(self, request, *args, **kwargs):
        """Validate the current password and save a new password.

        Args:
            request: An authenticated request containing the old and new passwords.
            *args: Additional positional arguments passed by Django REST Framework.
            **kwargs: Additional keyword arguments passed by Django REST Framework.

        Returns:
            A 200 response when the password is changed. Invalid input is
            returned as a DRF validation response.
        """
        serializer = self.serializer_class(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {
                "status": "success",
                "message": "Congratulations sweetheart, Password changed successfully",
            },
            status=status.HTTP_200_OK,
        )


class ResetPasswordApiView(generics.GenericAPIView):
    """Request a password-reset token for an email address.

    The endpoint returns the same response whether or not an account exists,
    to avoid disclosing registered email addresses. In the current test setup,
    the reset token is sent by email using Django's configured mail backend.
    """

    serializer_class = ResetPasswordserializer
    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetIPThrottle, PasswordResetThrottle]

    def post(self, request, *args, **kwargs):
        """Validate the email and send a reset token when the account exists.

        Args:
            request: The HTTP request containing the email address.
            *args: Additional positional arguments passed by Django REST Framework.
            **kwargs: Additional keyword arguments passed by Django REST Framework.

        Returns:
            A 200 response with a generic message that does not reveal whether
            the email is associated with an account.
        """
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        user = User.objects.filter(email__iexact=email).first()
        if user is not None:
            reset_token = PasswordResetToken.for_user(user=user)
            reset_path = reverse(
                "reset-password-confirm", kwargs={"token": str(reset_token)}
            )
            send_mail(
                "Weather API password reset, here's a reset link for you honey",
                request.build_absolute_uri(reset_path),
                "from@example.com",
                [email],
                fail_silently=False,
            )

        return Response(
            {
                "details": (
                    "If an account exists for this email, a password reset "
                    "message will be sent, be patient and check your email inbox,\
                    sweetie. If you don't see it, please check your spam folder."
                )
            },
            status=status.HTTP_200_OK,
        )


class ResetPasswordConfirmApiView(APIView):
    """Confirm a password reset using the token delivered by email.

    This public endpoint accepts a new password and its confirmation. The
    serializer validates the token and password before updating the account.
    """

    permission_classes = [AllowAny]
    serializer_class = ResetPasswordConfirmSerializer
    throttle_classes = [PasswordResetConfirmIPThrottle]

    def post(self, request, *args, **kwargs):
        """Validate the submitted password and apply the reset token.

        Args:
            request: The request containing the new password and confirmation.
            *args: Additional positional arguments passed by Django REST Framework.
            **kwargs: URL arguments, including the password-reset token.

        Returns:
            A 200 response when the password is reset. Invalid tokens or
            password data are returned as DRF validation errors.
        """
        token = kwargs.get("token")

        serializer = self.serializer_class(data=request.data, context={"token": token})
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(
            {"message": "Password has been reset successfully. You can now log in."},
            status=status.HTTP_200_OK,
        )

    def get(self, request, *args, **kwargs):
        """Validate the reset token and explain how to submit the new password."""
        token = kwargs.get("token")
        try:
            validated_token = tokens.UntypedToken(token)
            if validated_token.get("token_type") != "password_reset":
                raise TokenError("Invalid token type.")
            user = User.objects.get(id=validated_token["user_id"])
            current_hash_snippet = hashlib.sha256(
                user.password.encode("utf-8")
            ).hexdigest()[:8]
            if validated_token["pwd_hash"] != current_hash_snippet:
                return Response(
                    {"detail": "This reset link has already been used or is expired."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        except (TokenError, KeyError, User.DoesNotExist):
            return Response(
                {"detail": "Token is invalid or expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "detail": (
                    "Reset token is valid. Send a POST request to this URL "
                    "with 'new_password' and 'confirm_password' to reset your password."
                )
            },
            status=status.HTTP_200_OK,
        )


class SendActivationApiView(APIView):
    """Send or resend an email-verification message to the current user.

    The endpoint requires authentication, rejects accounts that are already
    verified, and applies a per-user request throttle.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = [ActivationEmailThrottle, ActivationEmailByIPThrottle]
    serializer_class = SendActivationSerializer

    def post(self, request, *args, **kwargs):
        """Create and email a short-lived activation link.

        Args:
            request: An authenticated request from the account to verify.
            *args: Additional positional arguments passed by Django REST Framework.
            **kwargs: Additional keyword arguments passed by Django REST Framework.

        Returns:
            A 200 response with a generic delivery message. Verified accounts
            are rejected by the serializer and excessive requests are throttled.
        """
        serializer = self.serializer_class(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        user = request.user

        activation_token = SendActivationToken.for_user(user=user)
        activation_path = reverse(
            "activation-confirm", kwargs={"token": str(activation_token)}
        )
        send_mail(
            "Verify your Weather API email address",
            request.build_absolute_uri(activation_path),
            "from@example.com",
            [user.email],
            fail_silently=False,
        )

        return Response(
            {
                "details": (
                    "If your account is not verified, a verification message "
                    "will be sent. Check your inbox and spam folder."
                )
            },
            status=status.HTTP_200_OK,
        )


class ConfirmApiViewActivation(APIView):
    """Public endpoint that verifies an account from its email token."""

    permission_classes = [AllowAny]
    throttle_classes = [ActivationConfirmIPThrottle]

    def get(self, request, token, *args, **kwargs):
        """Validate the token and mark its associated account as verified.

        Args:
            request: The public HTTP request opened from the verification link.
            token: The signed activation token from the URL.
            *args: Additional positional arguments passed by Django REST Framework.
            **kwargs: Additional keyword arguments passed by Django REST Framework.

        Returns:
            A 200 response when verification succeeds or was already completed;
            a 400 response for an invalid or expired token.
        """
        try:
            activation_token = SendActivationToken(token)
            user_id = activation_token["user_id"]
            user_obj = User.objects.get(pk=user_id)
        except (TokenError, KeyError, User.DoesNotExist):
            return Response(
                {"details": "This activation link is invalid or has expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if user_obj.is_verified:
            return Response(
                {"details": "This account has already been verified."},
                status=status.HTTP_200_OK,
            )

        user_obj.is_verified = True
        user_obj.save(update_fields=["is_verified"])

        return Response(
            {"details": "Your account has been verified successfully."},
            status=status.HTTP_200_OK,
        )


class ProfileRetrieveUpdateView(generics.RetrieveUpdateAPIView):
    """Retrieve or update the authenticated user's profile and preferences."""

    permission_classes = [IsAuthenticated]
    serializer_class = ProfileSerializer

    def get_object(self):
        return Profile.objects.select_related("user", "city").get_or_create(
            user=self.request.user
        )[0]

    def perform_update(self, serializer):
        profile = serializer.save()
        if serializer.context.get("email_changed"):
            user = profile.user

            for token in OutstandingToken.objects.filter(user=user):
                BlacklistedToken.objects.get_or_create(token=token)

            activation_token = SendActivationToken.for_user(user=user)
            activation_path = reverse(
                "activation-confirm", kwargs={"token": str(activation_token)}
            )
            send_mail(
                "Verify your Weather API email address",
                self.request.build_absolute_uri(activation_path),
                getattr(settings, "DEFAULT_FROM_EMAIL", "from@example.com"),
                [user.email],
                fail_silently=False,
            )
