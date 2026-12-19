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


def _convert_wind(wind, system):
    """Return a copy of a wind block with ``speed`` in the given unit system.

    Args:
        wind: Mapping that may contain a metric ``speed`` in meters per second.
        system: The target ``UnitSystem``.

    Returns:
        A new dictionary; other keys (such as ``direction``) are unchanged.
    """
    converted = dict(wind)
    if "speed" in converted:
        converted["speed"] = _round_if_number(
            convert_wind_speed(converted["speed"], system)
        )
    return converted


def _units_block(system):
    """Build the ``units`` block that tells the client how to read the numbers."""
    return {
        "system": system,
        **UNIT_LABELS[system],
    }


class UnitsQuerySerializer(serializers.Serializer):
    """Validate the optional ``units`` query parameter."""

    units = serializers.ChoiceField(choices=UnitSystem.choices, required=False)


class WeatherQuerySerializer(UnitsQuerySerializer):
    """Validate a weather request's city and optional unit-system override.

    Used by both current-weather and forecast endpoints. ``city`` is a required
    database primary key. ``units`` may be ``metric`` or ``imperial``; when it
    is omitted, the view uses the authenticated user's profile preference and
    falls back to metric if no preference is available.
    """

    city = serializers.PrimaryKeyRelatedField(queryset=City.objects.all())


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
    units = serializers.DictField(read_only=True)

    def to_representation(self, instance):
        """Convert measurements and attach the requested unit metadata."""
        system = self.context.get("units") or UnitSystem.METRIC
        data = super().to_representation(instance)

        data["temperature"] = _convert_temperatures(data.get("temperature", {}), system)
        data["wind"] = _convert_wind(data.get("wind", {}), system)
        data["units"] = _units_block(system)
        return data


class ForecastWeatherSerializer(serializers.Serializer):
    """Serialize a normalized forecast for the API response.

    The input data is expected to contain ``city``, ``items`` (a list of
    forecast entries), and ``source``, all in metric units. Each entry's
    temperatures and wind speed are converted according to the ``units`` value
    in the serializer context. A single ``units`` block describes the whole
    response.
    """

    city = serializers.DictField()
    items = serializers.ListField(child=serializers.DictField())
    source = serializers.DictField()
    units = serializers.DictField(read_only=True)

    def to_representation(self, instance):
        """Convert every forecast entry and attach the requested unit metadata."""
        system = self.context.get("units") or UnitSystem.METRIC
        data = super().to_representation(instance)

        data["items"] = [
            {
                **entry,
                "temperature": _convert_temperatures(
                    entry.get("temperature", {}), system
                ),
                "wind": _convert_wind(entry.get("wind", {}), system),
            }
            for entry in data.get("items", [])
        ]

        data["units"] = _units_block(system)

        return data
