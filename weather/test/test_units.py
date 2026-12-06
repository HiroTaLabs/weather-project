from django.test import SimpleTestCase

from weather.units import (
    UNIT_LABELS,
    UnitSystem,
    celsius_to_fahrenheit,
    convert_temperature,
    convert_wind_speed,
    ms_to_mph,
)


class UnitConversionTests(SimpleTestCase):
    """Test unit-system definitions and metric weather conversions.

    These tests verify supported systems, display labels, temperature and wind
    conversions, and the handling of values that may be unavailable.
    """

    def test_celsius_to_fahrenheit(self):
        """Convert Celsius values, including negative and decimal values."""
        self.assertEqual(celsius_to_fahrenheit(0), 32)
        self.assertEqual(celsius_to_fahrenheit(100), 212)
        self.assertEqual(celsius_to_fahrenheit(-40), -40)
        self.assertEqual(celsius_to_fahrenheit(-2.5), 27.5)
        self.assertEqual(celsius_to_fahrenheit(11.27), 52.286)

    def test_ms_to_mph(self):
        """Convert meters per second to miles per hour."""
        self.assertEqual(ms_to_mph(0), 0)
        self.assertAlmostEqual(ms_to_mph(10), 22.3693629, places=5)

    def test_convert_temperature_metric_and_imperial(self):
        """Leave metric temperatures unchanged and convert imperial ones."""
        self.assertEqual(convert_temperature(20, UnitSystem.METRIC), 20)
        self.assertEqual(convert_temperature(20, UnitSystem.IMPERIAL), 68)
        self.assertEqual(convert_temperature(100, UnitSystem.IMPERIAL), 212)

    def test_convert_wind_speed_metric_and_imperial(self):
        """Leave metric wind speeds unchanged and convert imperial ones."""
        self.assertEqual(convert_wind_speed(10, UnitSystem.METRIC), 10)
        self.assertAlmostEqual(
            convert_wind_speed(10, UnitSystem.IMPERIAL),
            22.3693629,
            places=5
        )

    def test_none_values_remain_none(self):
        """Keep unavailable temperature and wind values as None."""
        for system in (UnitSystem.IMPERIAL, UnitSystem.METRIC):
            with self.subTest(system=system):
                self.assertIsNone(convert_temperature(None, system))
                self.assertIsNone(convert_wind_speed(None, system))

    def test_unit_system_members_and_labels(self):
        """Ensure every supported system has temperature and wind labels."""
        self.assertEqual(
            {member.value for member in UNIT_LABELS},
            {"metric", "imperial"}
        )
        for member in UnitSystem:
            with self.subTest(member=member):
                self.assertIn(member, UNIT_LABELS)
                self.assertIn("temperature", UNIT_LABELS[member])
                self.assertIn("wind_speed", UNIT_LABELS[member])

    def test_unit_system_has_exactly_supported_members(self):
        """Ensure no unit system outside metric and imperial is exposed."""
        self.assertEqual(
            {member.value for member in UnitSystem},
            {"metric", "imperial"},
        )

    def test_unit_labels_have_exact_values(self):
        """Verify the public label mapping returned by the API serializer."""
        self.assertEqual(
            UNIT_LABELS[UnitSystem.METRIC],
            {"temperature": "°C", "wind_speed": "m/s"},
        )
        self.assertEqual(
            UNIT_LABELS[UnitSystem.IMPERIAL],
            {"temperature": "°F", "wind_speed": "mph"},
        )
