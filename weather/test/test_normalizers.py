import copy
import json
from pathlib import Path
from types import SimpleNamespace
from django.test import SimpleTestCase

from .base import NoNetworkMixin
from weather.normalizers import (
    _to_iso_utc,
    normalize_current_weather,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _load_fixture(filename: str) -> dict:
    with (FIXTURES_DIR / filename).open("r", encoding="utf-8") as f:
        return json.load(f)


def _make_city(city_id=18147, name="DB City Name", country="IR"):
    return SimpleNamespace(id=city_id, name=name, country=country)


class NormalizerTests(NoNetworkMixin, SimpleTestCase):
    """Test provider-payload normalization without database or network access."""

    def setUp(self):
        super().setUp()
        self.raw_current = _load_fixture("current_weather.json")
        self.raw_forecast = _load_fixture("forecast.json")

    def test_to_iso_utc_epoch_zero(self):
        self.assertEqual(_to_iso_utc(0), "1970-01-01T00:00:00Z")
        self.assertTrue(_to_iso_utc(0).endswith("Z"))
        self.assertNotIn("+00:00", _to_iso_utc(0))

    def test_current_weather_full_fixture_and_city_from_db(self):
        city = _make_city(city_id=999, name="Custom DB Tehran")
        raw = copy.deepcopy(self.raw_current)
        raw["name"] = "Provider Ignored Name"

        result = normalize_current_weather(raw, city)

        self.assertEqual(
            result["city"],
            {
                "id": 999,
                "name": "Custom DB Tehran",
                "country": "IR",
                "timezone_offset": raw["timezone"]
            },
        )
        self.assertTrue(result["observed_at"].endswith("Z"))
        self.assertEqual(result["observed_at"], _to_iso_utc(raw["dt"]))
        self.assertEqual(result["temperature"]["current"], raw["main"]["temp"])
        self.assertEqual(result["temperature"]["feels_like"], raw["main"]["feels_like"])
        self.assertEqual(result["temperature"]["min"], raw["main"]["temp_min"])
        self.assertEqual(result["temperature"]["max"], raw["main"]["temp_max"])
        self.assertEqual(
            result["source"],
            {"provider": "OpenWeatherMap", "cached": False}
        )

        if "sunrise" in raw.get("sys", {}):
            self.assertEqual(
                result["sun"]["sunrise"],
                _to_iso_utc(raw["sys"]["sunrise"])
            )
        if "sunset" in raw.get("sys", {}):
            self.assertEqual(
                result["sun"]["sunset"],
                _to_iso_utc(raw["sys"]["sunset"])
            )

    def test_current_weather_optional_fields_default_to_none(self):
        city = _make_city()
        minimal_raw = {
            "timezone": 12600,
            "dt": 1733386873,
            "weather": [
                {
                    "id": 800,
                    "main": "Clear",
                    "description": "clear sky",
                    "icon": "01d",
                }
            ],
            "main": {
                "temp": 10.0,
                "feels_like": 9.5,
                "temp_min": 9.0,
                "max": 11.0,
                "temp_max": 11.0,
                "humidity": 50,
                "pressure": 1015,
            },
            "sys": {},
        }

        result = normalize_current_weather(minimal_raw, city)

        self.assertIsNone(result["atmosphere"]["visibility"])
        self.assertIsNone(result["wind"]["speed"])
        self.assertIsNone(result["wind"]["direction"])
        self.assertIsNone(result["sun"]["sunrise"])
        self.assertIsNone(result["sun"]["sunset"])
