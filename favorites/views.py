from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from weather.preferences import resolve_unit_system
from weather.serializers import UnitsQuerySerializer
from weather.throttles import WeatherUserThrottle

from .models import FavoriteCity, WeatherAlert
from .permissions import IsOwner
from .serializers import (
    FavoriteCitySerializer,
    FavoriteCityDetailSerializer,
    WeatherAlertSerializer,
)
from .throttles import FavoritesWriteThrottle


class FavoriteCityListCreateView(generics.ListCreateAPIView):
    """List the request user's favorites or add a city to that list.

    The queryset is restricted to the authenticated user. Creation requests
    use the dedicated write throttle; list requests do not consume it.
    """

    permission_classes = [IsAuthenticated]
    pagination_class = None
    serializer_class = FavoriteCitySerializer

    def get_queryset(self):
        """Return only this user's favorites with city relations preloaded."""
        return FavoriteCity.objects.filter(user=self.request.user).select_related(
            "city"
        )

    def get_throttles(self):
        """Apply the favorites write throttle to creation requests only."""
        if self.request.method == "POST":
            return [FavoritesWriteThrottle()]
        return []


class FavoriteCityDetailView(generics.RetrieveDestroyAPIView):
    """Retrieve or delete one of the authenticated user's favorites.

    The owner-filtered queryset scopes object lookup, while ``IsOwner`` adds
    object-level defense in depth. Retrieval may include current weather;
    deletion is subject to the favorites write throttle.
    """

    permission_classes = [IsAuthenticated, IsOwner]
    serializer_class = FavoriteCityDetailSerializer

    def get_queryset(self):
        """Limit object lookup to the request user and preload the city."""
        return FavoriteCity.objects.filter(user=self.request.user).select_related(
            "city"
        )

    def get_throttles(self):
        """Apply the favorites write throttle only to deletion requests."""
        if self.request.method == "DELETE":
            return [FavoritesWriteThrottle()]
        return []

    def _weather_quota_allowed(self):
        """Check whether current-weather enrichment is within the user's quota."""
        if self.request.method != "GET":
            return False
        throttles = WeatherUserThrottle()
        return throttles.allow_request(self.request, self)

    def get_serializer_context(self):
        """Pass resolved units and weather-quota status to the detail serializer."""
        context = super().get_serializer_context()

        query = UnitsQuerySerializer(data=self.request.query_params)
        query.is_valid(raise_exception=True)

        context["units"] = resolve_unit_system(
            self.request,
            query.validated_data.get("units"),
        )
        context["weather_quota_allowed"] = self._weather_quota_allowed()
        return context


class WeatherAlertListView(generics.ListAPIView):
    """List the authenticated user's alerts, optionally filtered by read state.

    The queryset is user-scoped and preloads favorite/city relations. The
    ``is_read`` query parameter accepts true/1 or false/0; other values leave
    the list unfiltered. A ``units`` query value is passed to the serializer
    for display-temperature formatting.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = WeatherAlertSerializer

    def get_queryset(self):
        """Return only this user's alerts with their favorite cities loaded."""
        qs = WeatherAlert.objects.filter(user=self.request.user).select_related(
            "favorite_city__city"
        )
        is_read = self.request.query_params.get("is_read")
        if is_read is not None:
            normalized = is_read.strip().lower()
            if normalized in ("true", "1"):
                qs = qs.filter(is_read=True)
            elif normalized in ("false", "0"):
                qs = qs.filter(is_read=False)
        return qs

    def get_serializer_context(self):
        """Pass an optional response-unit override to the alert serializer."""
        context = super().get_serializer_context()
        units = self.request.query_params.get("units")
        if units:
            context["units"] = units
        return context


class WeatherAlertMarkReadView(APIView):
    """Mark one of the authenticated user's weather alerts as read."""

    permission_classes = [IsAuthenticated, IsOwner]

    def post(self, request, pk):
        """Set the alert's read flag and return its serialized representation."""
        alert = get_object_or_404(WeatherAlert, pk=pk, user=request.user)
        self.check_object_permissions(request, alert)
        if not alert.is_read:
            alert.is_read = True
            alert.save(update_fields=["is_read"])
        return Response(
            WeatherAlertSerializer(alert, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )


class WeatherAlertMarkAllReadView(APIView):
    """Mark all unread weather alerts belonging to the request user as read."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        """Update unread alerts in one query and return the number changed."""
        updated = WeatherAlert.objects.filter(user=request.user, is_read=False).update(
            is_read=True
        )
        return Response({"updated": updated}, status=status.HTTP_200_OK)
