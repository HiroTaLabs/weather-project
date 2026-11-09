from django.contrib.auth import get_user_model
from django.core.mail import send_mail 
from rest_framework.views import APIView
from rest_framework import generics
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken

from .serializers import ChangePasswordSerializer, ResetPasswordserializer, SignUpSerializer, LogoutSerializer

User = get_user_model()


class SignUpApiView(APIView):
    permission_classes = [AllowAny]
    serializer_class = SignUpSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = RefreshToken.for_user(user)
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

class ResetPasswordApiView(generics.GenericAPIView):
    serializer_class = ResetPasswordserializer
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        send_mail(
            "Subject here",
            "Hello world!!!.",
            "from@example.com",
            ["to@example.com"],
            fail_silently=False,
        )
        return Response(
            {'message': 'Email sent successfully!'},
            status=status.HTTP_200_OK,
        )