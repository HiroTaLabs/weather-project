from rest_framework import filters, generics
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny

from .models import City
from .serializers import CitySerializer


class CityPagination(PageNumberPagination):
    page_size = 20


class CityListView(generics.ListAPIView):
    serializer_class = CitySerializer
    permission_classes = [AllowAny]
    pagination_class = CityPagination
    filter_backends = [filters.SearchFilter]
    search_fields = ["^name", "country"]

    def get_queryset(self):
        return City.objects.only(
            "id",
            "name",
            "country",
            "lat",
            "lon"
        ).order_by("name", "id")
