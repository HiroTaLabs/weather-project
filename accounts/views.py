from rest_framework.response import Response
from rest_framework import status, generics

from .serializers import SingUpSerializer


class SingUpApiView(generics.GenericAPIView):
    serializer_class = SingUpSerializer
    
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(
            {"message": "User created successfully", "our dear user": serializer.data},
            status=status.HTTP_201_CREATED
        )