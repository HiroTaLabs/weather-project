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
