from django.test import SimpleTestCase

from weather.units import (
    celsius_to_fahrenheit,
    ms_to_mph,
)


class UnitConversionTests(SimpleTestCase):
    def test_celsius_to_fahrenheit(self):
        self.assertEqual(celsius_to_fahrenheit(0), 32)
        self.assertEqual(celsius_to_fahrenheit(100), 212)
        self.assertEqual(celsius_to_fahrenheit(-40), -40)
        self.assertEqual(celsius_to_fahrenheit(-2.5), 27.5)
        self.assertEqual(celsius_to_fahrenheit(11.27), 52.286)

    def test_ms_to_mph(self):
        self.assertEqual(ms_to_mph(0), 0)
        self.assertAlmostEqual(ms_to_mph(10), 22.3693629, places=5)
