from django.contrib.auth import get_user_model
from django.core.mail import send_mail

from rest_framework.views import APIView
from rest_framework import generics
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from rest_framework_simplejwt import tokens

from .serializers import (
    ChangePasswordSerializer,
    ResetPasswordserializer,
    SignUpSerializer,
    LogoutSerializer,
    ResetPasswordConfirmSerializer,
    SendActivationSerializer,
)

from .tokens import PasswordResetToken, SendActivationToken

User = get_user_model()


class SignUpApiView(APIView):
    """Register a user and return an access and refresh token pair.

    Registration is public. Request data is validated by ``SignUpSerializer``;
    invalid input receives the standard DRF validation response.
    """

    permission_classes = [AllowAny]
    serializer_class = SignUpSerializer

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
        serializer = self.serializer_class(data=request.data)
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

        user = serializer.validated_data["user"]
        if user is not None:
            reset_token = PasswordResetToken.for_user(user=user)
            send_mail(
                "Weather API password reset, here's a reset link for you honey",
                f"http://127.0.0.1:8000/api/accounts/reset-password/confirm/{str(reset_token)}",
                "from@example.com",
                [email],
                fail_silently=False,
            )

        return Response(
            {
                "details": (
                    "If an account exists for this email, a password reset "
                    "message will be sent, be patient and check your email inbox, sweetie. If you don't see it, please check your spam folder."
                )
            },
            status=status.HTTP_200_OK,
        )

class ResetPasswordConfirmApiView(APIView):
    permission_classes = [AllowAny]
    serializer_class = ResetPasswordConfirmSerializer
    
    def post(self, request, *args, **kwargs):
        token = kwargs.get("token")
        
        serializer = self.serializer_class(
            data=request.data,
            context={"token": token}
            )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        
        return Response(
            {"message": "Password has been reset successfully. You can now log in."},
            status=status.HTTP_200_OK,
        )
        
class SendActivationApiView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = SendActivationSerializer
    
    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(
            data=request.data, 
            context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        user = request.user
    
        activation_token = SendActivationToken.for_user(user=user)
        send_mail(
            "Weather API Activation email, looks like you seriously want to join us dear",
            f"http://127.0.0.1:8000/api/accounts/send-activation/confirm/{str(activation_token)}",
            "from@example.com",
            [user.email],
            fail_silently=False,
        )

        return Response(
            {
                "details": (
                    "If an account exists for this email, a Activation"
                    "message will be sent, be patient and check your email inbox, sweetie. If you don't see it, please check your spam folder."
                )
            },
            status=status.HTTP_200_OK,
        )
    