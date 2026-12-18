from rest_framework.generics import ListCreateAPIView
from rest_framework.permissions import IsAuthenticated

from .models import FavoriteCity
from .serializers import FavoriteCitySerializers


class FavoriteCityListCreateView(ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    pagination_class = None
    serializer_class = FavoriteCitySerializers

    def get_queryset(self):
        queryset = FavoriteCity.objects.filter(
            user=self.request.user
        ).select_related("city")

        return queryset
