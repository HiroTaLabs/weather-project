import hashlib
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.mail import send_mail 

from rest_framework.views import APIView
from rest_framework import generics
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from rest_framework_simplejwt import tokens

from .serializers import ChangePasswordSerializer, ResetPasswordserializer, SignUpSerializer, LogoutSerializer

User = get_user_model()


class SignUpApiView(APIView):
    permission_classes = [AllowAny]
    serializer_class = SignUpSerializer

    def post(self, request, *args, **kwargs):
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
    permission_classes = [IsAuthenticated]
    serializer_class = LogoutSerializer

    def post(self, request, *args, **kwargs):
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
    serializer_class = ChangePasswordSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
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


class PasswordResetToken(tokens.Token):
    token_type = 'password_reset'
    lifetime = timedelta(minutes=15)
    
    @classmethod
    def for_user(cls, user):
        """
        Generate a reset password token for the given user.
        The token will include a hash of the user's current password to ensure that
        the token becomes invalid if the user changes their password.
        """
        token = super().for_user(user)
        password_hash_snippet = hashlib.sha256(user.password.encode()).hexdigest()[:8]
        token['pwd_hash'] = password_hash_snippet
        
        return token
    
class ResetPasswordApiView(generics.GenericAPIView):
    serializer_class = ResetPasswordserializer
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        user = User.objects.filter(email__iexact=email).first()
        if user is not None:
            reset_token = PasswordResetToken.for_user(user=user)
            send_mail(
                "Weather API password reset, here's a reset link for you honey",
                f"Your reset token is here dearest: {str(reset_token)}",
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
        