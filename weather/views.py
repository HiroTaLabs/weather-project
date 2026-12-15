from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import (
    CurrentWeatherSerializer,
    WeatherQuerySerializer,
    ForecastWeatherSerializer,
)

from .services import get_current_weather, get_forecast
from .units import UnitSystem
from weather.throttles import WeatherAnonThrottle, WeatherUserThrottle

from accounts.models import Profile


def resolve_unit_system(request, requested_units):
    """Choose the unit system for a response.

    Priority: the ``units`` query parameter, then the user's profile
    preference, then metric.

    Args:
        request: The current request. Its user may be anonymous.
        requested_units: The validated ``units`` query value, or ``None``.

    Returns:
        A ``UnitSystem`` value.
    """

    if requested_units:
        return requested_units

    profile = getattr(request.user, "profile", None)
    if profile and profile.preferred_units == Profile.TemperatureUnit.FAHRENHEIT:
        return UnitSystem.IMPERIAL

    return UnitSystem.METRIC


class CurrentWeatherView(APIView):
    """Return the current weather for a city from our own city list.

    Query parameters:
        city: Required id of a city in the database.
        units: Optional ``metric`` or ``imperial``. Defaults to the user's
            profile preference, then metric.
    """

    permission_classes = [AllowAny]
    throttle_classes = [WeatherAnonThrottle, WeatherUserThrottle]

    def get(self, request):
        """Validate the query, fetch normalized weather, and build the response."""

        query = WeatherQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        city = query.validated_data["city"]
        units = resolve_unit_system(request, query.validated_data.get("units"))

        normalized = get_current_weather(city)

        serializer = CurrentWeatherSerializer(
            normalized,
            context={"units": units, "request": request},
        )
        return Response(serializer.data, status=status.HTTP_200_OK)


class ForecastWeatherView(APIView):
    """Return the forecast for a city from our own city list.

    Query parameters:
        city: Required id of a city in the database.
        units: Optional ``metric`` or ``imperial``. Defaults to the user's
            profile preference, then metric.
    """

    permission_classes = [AllowAny]
    throttle_classes = [WeatherAnonThrottle, WeatherUserThrottle]

    def get(self, request):
        """Validate the query, fetch normalized forecast, and build the response."""

        query = WeatherQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        city = query.validated_data["city"]
        units = resolve_unit_system(request, query.validated_data.get("units"))

        normalized = get_forecast(city)

        serializer = ForecastWeatherSerializer(
            normalized,
            context={"units": units, "request": request},
        )
        return Response(serializer.data, status=status.HTTP_200_OK)
