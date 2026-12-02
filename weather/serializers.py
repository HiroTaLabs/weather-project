from rest_framework import serializers

from locations.models import City

from .units import UnitSystem


class WeatherQuerySerializer(serializers.Serializer):
    """Validate the query parameters of a weather request."""
    city = serializers.PrimaryKeyRelatedField(queryset=City.objects.all())
    units = serializers.ChoiceField(
        choices=UnitSystem.choices,
        required=False,
        default="metric"
    )


class WeatherCitySerializer(serializers.Serializer):
    """City block of the weather response."""

    id = serializers.IntegerField()
    name = serializers.CharField()
    country = serializers.CharField()
