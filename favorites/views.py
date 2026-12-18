from rest_framework.generics import ListCreateAPIView
from rest_framework.permissions import IsAuthenticated

from .models import FavoriteCity


class FavoriteCityListCreateView(ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        queryset = FavoriteCity.objects.filter(
            user=self.request.user
        ).select_related("city")

        return queryset
