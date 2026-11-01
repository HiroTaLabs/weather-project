from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status

from .serializers import SingUpSerializer


class SingUpApiView(APIView):
    permission_classes = [AllowAny]
    serializer_class = SingUpSerializer
    
    def post(self, request, *args, **kwargs):
        serializer = SingUpSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(
            {"message": "User created successfully", "our dear user": serializer.data},
            status=status.HTTP_201_CREATED
        )