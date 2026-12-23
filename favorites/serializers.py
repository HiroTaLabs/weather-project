import logging
from django.contrib.auth import get_user_model
from django.db import transaction, IntegrityError
from rest_framework import serializers

from locations.models import City
from weather.serializers import CurrentWeatherSerializer
from weather.services import get_current_weather
from weather.exceptions import WeatherProviderError
from weather.units import UNIT_LABELS, UnitSystem, convert_temperature


from .models import FavoriteCity, WeatherAlert

logger = logging.getLogger(__name__)


class FavoriteCitySerializer(serializers.ModelSerializer):
    """Represent favorite-city records for listing and creation.

    Clients provide a city primary key. The URL, city name, country, and
    creation timestamp are output fields. Duplicate favorites are rejected,
    and creation enforces the per-user favorite limit transactionally.
    """

    url = serializers.HyperlinkedIdentityField(
        view_name="favorite-city-detail",
    )
    city = serializers.PrimaryKeyRelatedField(
        queryset=City.objects.all(), pk_field=serializers.IntegerField()
    )
    city_name = serializers.CharField(source="city.name", read_only=True)
    country = serializers.CharField(source="city.country", read_only=True)

    class Meta:
        """Declare the model fields exposed by the list/create API."""

        model = FavoriteCity
        fields = ["url", "id", "city", "city_name", "country", "created_at"]
        read_only_fields = ["url", "id", "city_name", "country", "created_at"]

    def validate(self, attrs):
        """Reject a city already saved by the request's authenticated user.

        Args:
            attrs: Deserialized input fields, including the selected city.

        Raises:
            serializers.ValidationError: If the user already favorited the city.

        Returns:
            The validated input fields unchanged.
        """
        request = self.context.get("request")
        user = getattr(request, "user", None)
        city = attrs.get("city")

        if user and user.is_authenticated and city is not None:
            if FavoriteCity.objects.filter(user=user, city=city).exists():
                raise serializers.ValidationError(
                    {"city": "This city is already in your favorites honey."}
                )

        return attrs

    def create(self, validated_data):
        """Create a favorite while enforcing the per-user maximum atomically.

        Locks the user row so concurrent requests cannot exceed the limit, then
        relies on the database uniqueness constraint as a final duplicate guard.

        Args:
            validated_data: Validated fields, including the city relation.

        Raises:
            serializers.ValidationError: If the user reached the favorite cap
                or the city is already favorited.

        Returns:
            The newly created ``FavoriteCity`` instance.
        """
        user = self.context["request"].user

        with transaction.atomic():
            get_user_model().objects.select_for_update().get(pk=user.pk)

            count = FavoriteCity.objects.filter(user=user).count()
            if count >= FavoriteCity.MAX_FAVORITES_PER_USER:
                raise serializers.ValidationError(
                    f"You can save at most {FavoriteCity.MAX_FAVORITES_PER_USER} "
                    "favorite cities darling."
                )
            try:
                return FavoriteCity.objects.create(user=user, **validated_data)
            except IntegrityError:
                raise serializers.ValidationError(
                    {"city": "This city is already in your favorites."}
                ) from None


class FavoriteCityDetailSerializer(serializers.ModelSerializer):
    """Represent a favorite and attach its current weather when available.

    Weather values use the unit system supplied in serializer context. Provider
    errors or a denied weather quota are represented as ``current_weather=None``
    so the favorite record itself can still be returned.
    """

    city = serializers.PrimaryKeyRelatedField(read_only=True)
    city_name = serializers.CharField(source="city.name", read_only=True)
    country = serializers.CharField(source="city.country", read_only=True)
    current_weather = serializers.SerializerMethodField()

    class Meta:
        """Expose favorite details as read-only response fields."""

        model = FavoriteCity
        fields = ["id", "city", "city_name", "country", "created_at", "current_weather"]
        read_only_fields = fields

    def get_current_weather(self, obj):
        """Fetch and serialize current weather for the favorite's city.

        Args:
            obj: Favorite record whose related city should be queried.

        Returns:
            Serialized current weather, or ``None`` if the weather quota is
            exhausted or the provider raises a known weather error.
        """
        if not self.context.get("weather_quota_allowed", False):
            return None
        try:
            normalized = get_current_weather(obj.city)
        except WeatherProviderError as exc:
            logger.warning(
                "Weather provider error for favorite city %s (city_id=%s): %s",
                obj.id,
                obj.city_id,
                type(exc).__name__,
                extra={
                    "favorite_id": obj.id,
                    "city_id": obj.city_id,
                    "error_type": type(exc).__name__,
                },
            )
            return None
        units = self.context.get("units", "metric")
        return CurrentWeatherSerializer(
            normalized,
            context={"units": units, "request": self.context.get("request")},
        ).data


class WeatherAlertSerializer(serializers.ModelSerializer):
    """Serialize an alert with city metadata and a display-unit temperature.

    The stored temperature remains in Celsius. The additional ``temperature``
    and ``unit`` fields are derived using the explicitly supplied unit system,
    the request user's profile preference, or metric as a fallback. All fields
    are read-only to API clients.
    """

    city_id = serializers.IntegerField(source="favorite_city.city_id", read_only=True)
    city_name = serializers.CharField(source="favorite_city.city.name", read_only=True)
    country = serializers.CharField(source="favorite_city.city.country", read_only=True)
    temperature = serializers.SerializerMethodField()
    unit = serializers.SerializerMethodField()

    class Meta:
        """Expose alert, favorite-city, and formatted temperature fields."""

        model = WeatherAlert
        fields = [
            "id",
            "favorite_city",
            "city_id",
            "city_name",
            "country",
            "alert_type",
            "temperature_c",
            "temperature",
            "unit",
            "sent_email",
            "is_read",
            "created_at",
        ]
        read_only_fields = fields

    def _resolve_units(self) -> str:
        """Choose units from serializer context, profile preference, or metric."""
        units = self.context.get("units")
        if units in (UnitSystem.METRIC, UnitSystem.IMPERIAL):
            return units
        request = self.context.get("request")
        profile = getattr(getattr(request, "user", None), "profile", None)
        if getattr(profile, "preferred_units", None) == "F":
            return UnitSystem.IMPERIAL
        return UnitSystem.METRIC

    def get_temperature(self, obj):
        """Return the stored Celsius temperature converted and rounded for display."""
        system = self._resolve_units()
        converted = convert_temperature(float(obj.temperature_c), system)
        return round(converted, 1) if converted is not None else None

    def get_unit(self, obj):
        """Return the display label matching the converted temperature value."""
        system = self._resolve_units()
        return UNIT_LABELS[system]["temperature"]
