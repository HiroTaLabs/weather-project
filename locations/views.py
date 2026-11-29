from rest_framework import filters, generics
from rest_framework.permissions import AllowAny

from .models import City
from .serializers import CitySerializer


class CityListView(generics.ListAPIView):
    queryset = City.objects.order_by("name", "id")
    serializer_class = CitySerializer
    permission_classes = [AllowAny]
    filter_backends = [filters.SearchFilter]
    search_fields = ["^name"]
