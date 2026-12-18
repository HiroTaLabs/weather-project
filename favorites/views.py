from rest_framework.generics import ListCreateAPIView, RetrieveDestroyAPIView
from rest_framework.permissions import IsAuthenticated

from .models import FavoriteCity
from .permissions import IsOwner
from .serializers import FavoriteCitySerializers, FavoriteCityDetailSerializer


class FavoriteCityListCreateView(ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    pagination_class = None
    serializer_class = FavoriteCitySerializers

    def get_queryset(self):
        return (
            FavoriteCity.objects.filter(user=self.request.user)
            .select_related("city")
        )


class FavoriteCityDetailView(RetrieveDestroyAPIView):
    permission_classes = [IsAuthenticated, IsOwner]
    serializer_class = FavoriteCityDetailSerializer

    def get_queryset(self):
        return (
            FavoriteCity.objects.filter(user=self.request.user)
            .select_related("city")
        )
