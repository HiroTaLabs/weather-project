from rest_framework import serializers

from locations.models import City

from .units import UnitSystem, UNIT_LABELS, convert_temperature, convert_wind_speed


class WeatherQuerySerializer(serializers.Serializer):
    """Validate the query parameters of a weather request."""

    city = serializers.PrimaryKeyRelatedField(queryset=City.objects.all())
    units = serializers.ChoiceField(
        choices=UnitSystem.choices,
        required=False,
        default=UnitSystem.METRIC
    )


class WeatherCitySerializer(serializers.Serializer):
    """City block of the weather response."""

    id = serializers.IntegerField()
    name = serializers.CharField()
    country = serializers.CharField()


class CurrentWeatherSerializer(serializers.Serializer):
    """Current weather block of the weather response."""

    city = WeatherCitySerializer()
    temperature = serializers.FloatField()
    humidity = serializers.IntegerField()
    pressure = serializers.IntegerField()
    wind_speed = serializers.FloatField()
    wind_direction = serializers.IntegerField()
    description = serializers.CharField()

    def to_representation(self, instance):
        """Convert units, round values, and add the unit labels"""
        system = self.context.get("units_system", UnitSystem.METRIC)
        data = dict(instance)
        data["temperature"] = convert_temperature(data["temperature"], system)
        data["wind_speed"] = convert_wind_speed(data["wind_speed"], system)
        data["temperature"] = round(data["temperature"], 1)

        result = super().to_representation(data)
        result["temperature"] = round(result["temperature"], 1)
        if result["wind_speed"] is not None:
            result["wind_speed"] = round(result["wind_speed"], 1)
        result["units"] = UNIT_LABELS[system]
        return result
