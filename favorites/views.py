from rest_framework.generics import ListCreateAPIView, RetrieveDestroyAPIView
from rest_framework.permissions import IsAuthenticated

from weather.preferences import resolve_unit_system
from weather.serializers import UnitsQuerySerializer
from weather.throttles import WeatherUserThrottle

from .models import FavoriteCity
from .permissions import IsOwner
from .serializers import FavoriteCitySerializers, FavoriteCityDetailSerializer
from .throttles import FavoritesWriteThrottle


class FavoriteCityListCreateView(ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    pagination_class = None
    serializer_class = FavoriteCitySerializers

    def get_queryset(self):
        return (
            FavoriteCity.objects.filter(user=self.request.user)
            .select_related("city")
        )

    def get_throttles(self):
        if self.request.method == "POST":
            return [FavoritesWriteThrottle()]
        return []


class FavoriteCityDetailView(RetrieveDestroyAPIView):
    permission_classes = [IsAuthenticated, IsOwner]
    serializer_class = FavoriteCityDetailSerializer

    def get_queryset(self):
        return (
            FavoriteCity.objects.filter(user=self.request.user)
            .select_related("city")
        )

    def get_throttles(self):
        if self.request.method == "DELETE":
            return [FavoritesWriteThrottle()]
        return []

    def _weather_quota_allowed(self):
        throttles = WeatherUserThrottle()
        return throttles.allow_request(self.request, self)

    def get_serializer_context(self):
        context = super().get_serializer_context()

        if self.request.method == "GET":
            quary = UnitsQuerySerializer(data=self.request.query_params)
            quary.is_valid(raise_exception=True)

            context["units"] = resolve_unit_system(
                self.request,
                quary.validated_data.get("units"),
            )
            context["weather_quota_allowed"] = self._weather_quota_allowed()
        return context
