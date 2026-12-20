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
    """List the request user's favorites or add a city to that list.

    The queryset is restricted to the authenticated user. Creation requests
    use the dedicated write throttle; list requests do not consume it.
    """

    permission_classes = [IsAuthenticated]
    pagination_class = None
    serializer_class = FavoriteCitySerializers

    def get_queryset(self):
        """Return only this user's favorites with city relations preloaded."""
        return (
            FavoriteCity.objects.filter(user=self.request.user)
            .select_related("city")
        )

    def get_throttles(self):
        """Apply the favorites write throttle to creation requests only."""
        if self.request.method == "POST":
            return [FavoritesWriteThrottle()]
        return []


class FavoriteCityDetailView(RetrieveDestroyAPIView):
    """Retrieve or delete one of the authenticated user's favorites.

    The owner-filtered queryset scopes object lookup, while ``IsOwner`` adds
    object-level defense in depth. Retrieval may include current weather;
    deletion is subject to the favorites write throttle.
    """

    permission_classes = [IsAuthenticated, IsOwner]
    serializer_class = FavoriteCityDetailSerializer

    def get_queryset(self):
        """Limit object lookup to the request user and preload the city."""
        return (
            FavoriteCity.objects.filter(user=self.request.user)
            .select_related("city")
        )

    def get_throttles(self):
        """Apply the favorites write throttle only to deletion requests."""
        if self.request.method == "DELETE":
            return [FavoritesWriteThrottle()]
        return []

    def _weather_quota_allowed(self):
        """Check whether current-weather enrichment is within the user's quota."""
        throttles = WeatherUserThrottle()
        return throttles.allow_request(self.request, self)

    def get_serializer_context(self):
        """Pass resolved units and weather-quota status to the detail serializer."""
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
