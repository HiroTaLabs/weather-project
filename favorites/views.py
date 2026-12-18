from rest_framework.generics import ListCreateAPIView, RetrieveDestroyAPIView
from rest_framework.permissions import IsAuthenticated

from accounts.models import Profile
from weather.units import UnitSystem

from .models import FavoriteCity
from .permissions import IsOwner
from .serializers import FavoriteCitySerializers, FavoriteCityDetailSerializer


def _resolve_favorite_units(request):

    requested = request.query_params.get("units")
    if requested in UnitSystem.values:
        return requested

    profile = getattr(request.user, "profile", None)
    if profile and profile.preferred_units == Profile.TemperatureUnit.FAHRENHEIT:
        return UnitSystem.IMPERIAL

    return UnitSystem.METRIC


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

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["units"] = _resolve_favorite_units(self.request)
        return context

    def get_queryset(self):
        return (
            FavoriteCity.objects.filter(user=self.request.user)
            .select_related("city")
        )
