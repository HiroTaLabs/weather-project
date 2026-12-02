from rest_framework import serializers

from locations.models import City

from .units import UnitSystem, UNIT_LABELS, convert_temperature, convert_wind_speed


class WeatherQuerySerializer(serializers.Serializer):
    """Validate the query parameters of a weather request."""

    city = serializers.PrimaryKeyRelatedField(queryset=City.objects.all())
    units = serializers.ChoiceField(
        choices=UnitSystem.choices,
        required=False,
        default=UnitSystem.METRIC,
    )


class WeatherCitySerializer(serializers.Serializer):
    """City block of the weather response."""

    id = serializers.IntegerField()
    name = serializers.CharField()
    country = serializers.CharField()


class CurrentWeatherSerializer(serializers.Serializer):
    """Current weather block of the weather response."""

    city = serializers.DictField()
    units = serializers.CharField()
    observed_at = serializers.CharField()
    condition = serializers.DictField()
    temperature = serializers.DictField()
    atmosphere = serializers.DictField()
    wind = serializers.DictField()
    sun = serializers.DictField()
    source = serializers.DictField()

    def to_representation(self, instance):
        """Convert units, round values, and add the unit labels"""
        system = self.context.get("units", UnitSystem.METRIC)
        data = super().to_representation(instance)

        temp_data = {}
        for key, value in data.get("temperature", {}).items():
            converted = convert_temperature(value, system)
            temp_data[key] = (
                round(converted, 1)
                if isinstance(converted, (int, float))
                else converted
            )

        wind_data = dict(data.get("wind", {}))
        if "speed" in wind_data:
            converted_speed = convert_wind_speed(wind_data["speed"], system)
            wind_data["speed"] = (
                round(converted_speed, 1)
                if isinstance(converted_speed, (int, float))
                else converted_speed
            )

        data["temperature"] = temp_data
        data["wind"] = wind_data
        data["unit"] = system
        data["unit_labels"] = UNIT_LABELS[system]
        return data
