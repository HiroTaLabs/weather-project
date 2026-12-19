import logging
from django.contrib.auth import get_user_model
from django.db import transaction, IntegrityError
from rest_framework import serializers

from locations.models import City
from weather.serializers import CurrentWeatherSerializer
from weather.services import get_current_weather
from weather.exceptions import WeatherProviderError

from .models import FavoriteCity

logger = logging.getLogger(__name__)


class FavoriteCitySerializer(serializers.ModelSerializer):
    """_summary_

    Args:
        serializers (_type_): _description_

    Raises:
        serializers.ValidationError: _description_
        serializers.ValidationError: _description_
        serializers.ValidationError: _description_

    Returns:
        _type_: _description_
    """
    url = serializers.HyperlinkedIdentityField(
        view_name="favorite-city-detail",
    )
    city = serializers.PrimaryKeyRelatedField(queryset=City.objects.all())
    city_name = serializers.CharField(source="city.name", read_only=True)
    country = serializers.CharField(source="city.country", read_only=True)

    class Meta:
        model = FavoriteCity
        fields = ["url", "id", "city", "city_name", "country", "created_at"]
        read_only_fields = ["url", "id", "city_name", "country", "created_at"]

    def validate(self, attrs):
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
    city = serializers.PrimaryKeyRelatedField(read_only=True)
    city_name = serializers.CharField(source="city.name", read_only=True)
    country = serializers.CharField(source="city.country", read_only=True)
    current_weather = serializers.SerializerMethodField()

    class Meta:
        model = FavoriteCity
        fields = ["id", "city", "city_name", "country", "created_at", "current_weather"]
        read_only_fields = fields

    def get_current_weather(self, obj):
        if not self.context.get("weather_quota_allowed", True):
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
