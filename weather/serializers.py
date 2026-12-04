"""Request validation and response serialization for weather endpoints."""

from rest_framework import serializers

from locations.models import City

from .units import UnitSystem, UNIT_LABELS, convert_temperature, convert_wind_speed


def _round_if_number(value):
    """Round a number to one decimal place; return anything else unchanged."""

    return round(value, 1) if isinstance(value, (int, float)) else value


def _convert_temperatures(temperatures, system):
    """Convert every metric temperature in a mapping to the given unit system.

    Args:
        temperatures: Mapping of names to Celsius values (values may be None).
        system: The target ``UnitSystem``.

    Returns:
        A new dictionary with converted values rounded to one decimal place.
    """
    return {
        key: _round_if_number(convert_temperature(value, system))
        for key, value in temperatures.items()
    }


class WeatherQuerySerializer(serializers.Serializer):
    """Validate a current-weather request's city and preferred unit system.

    ``city`` is a required database primary key. ``units`` may be ``metric``
    or ``imperial`` and defaults to metric when omitted.
    """

    city = serializers.PrimaryKeyRelatedField(queryset=City.objects.all())
    units = serializers.ChoiceField(
        choices=UnitSystem.choices,
        required=False,
        default=UnitSystem.METRIC,
    )


class WeatherCitySerializer(serializers.Serializer):
    """Serialize the public identity fields for a city in a weather response."""

    id = serializers.IntegerField()
    name = serializers.CharField()
    country = serializers.CharField()


class CurrentWeatherSerializer(serializers.Serializer):
    """Serialize normalized current weather for the API response.

    The input data is expected to contain city, timestamp, condition,
    temperature, atmosphere, wind, sun, and source sections. ``to_representation``
    converts temperature and wind speed according to the ``units`` value in the
    serializer context and includes matching labels in the response.
    """

    city = serializers.DictField()
    observed_at = serializers.CharField()
    condition = serializers.DictField()
    temperature = serializers.DictField()
    atmosphere = serializers.DictField()
    wind = serializers.DictField()
    sun = serializers.DictField()
    source = serializers.DictField()

    def to_representation(self, instance):
        """Convert measurements and attach the requested unit metadata.

        Numeric temperatures and wind speeds are rounded to one decimal place;
        missing values remain unchanged. The resulting ``units`` block reports
        the selected system and labels for temperature and wind speed.
        """
        system = self.context.get("units", UnitSystem.METRIC)
        data = super().to_representation(instance)

        temp_data = _convert_temperatures(data.get("temperature", {}), system)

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
        data["units"] = {
            "system": system,
            **UNIT_LABELS[system],
        }
        return data
