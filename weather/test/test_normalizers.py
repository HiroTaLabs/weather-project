import copy
import json
from pathlib import Path
from types import SimpleNamespace

from django.test import SimpleTestCase

from .base import NoNetworkMixin
from weather.exceptions import ProviderBadResponse
from weather.normalizers import (
    _to_iso_utc,
    normalize_current_weather,
    normalize_forecast,
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _load_fixture(filename: str) -> dict:
    """Load a JSON provider-response fixture from the local fixtures folder."""
    with (FIXTURES_DIR / filename).open("r", encoding="utf-8") as f:
        return json.load(f)


def _make_city(city_id=18147, name="DB City Name", country="IR"):
    """Build the lightweight city object required by the normalizer tests."""
    return SimpleNamespace(id=city_id, name=name, country=country)


class NormalizerTests(NoNetworkMixin, SimpleTestCase):
    """Test provider-payload normalization without database or network access."""

    def setUp(self):
        """Load canonical current-weather and forecast provider payloads."""
        super().setUp()
        self.raw_current = _load_fixture("current_weather.json")
        self.raw_forecast = _load_fixture("forecast.json")

    def test_to_iso_utc_epoch_zero(self):
        """Format the Unix epoch as a UTC ISO-8601 timestamp ending in Z."""
        self.assertEqual(_to_iso_utc(0), "1970-01-01T00:00:00Z")
        self.assertTrue(_to_iso_utc(0).endswith("Z"))
        self.assertNotIn("+00:00", _to_iso_utc(0))

    def test_current_weather_full_fixture_and_city_from_db(self):
        """Normalize all current fields and prefer stored city identity."""
        city = _make_city(city_id=999, name="Custom DB Tehran")
        raw = copy.deepcopy(self.raw_current)
        raw["name"] = "Provider Ignored Name"
        original_raw = copy.deepcopy(raw)

        result = normalize_current_weather(raw, city)

        self.assertEqual(
            result["city"],
            {
                "id": 999,
                "name": "Custom DB Tehran",
                "country": "IR",
                "timezone_offset": raw["timezone"],
            },
        )
        self.assertTrue(result["observed_at"].endswith("Z"))
        self.assertEqual(result["observed_at"], _to_iso_utc(raw["dt"]))
        self.assertEqual(result["temperature"]["current"], raw["main"]["temp"])
        self.assertEqual(result["temperature"]["feels_like"], raw["main"]["feels_like"])
        self.assertEqual(result["temperature"]["min"], raw["main"]["temp_min"])
        self.assertEqual(result["temperature"]["max"], raw["main"]["temp_max"])
        self.assertEqual(
            result["condition"],
            {
                "code": raw["weather"][0]["id"],
                "main": raw["weather"][0]["main"],
                "description": raw["weather"][0]["description"],
                "icon": raw["weather"][0]["icon"],
            },
        )
        self.assertEqual(
            result["atmosphere"],
            {
                "humidity": raw["main"]["humidity"],
                "pressure": raw["main"]["pressure"],
                "visibility": raw["visibility"],
            },
        )
        self.assertEqual(
            result["wind"],
            {
                "speed": raw["wind"]["speed"],
                "direction": raw["wind"]["deg"],
            },
        )
        self.assertEqual(
            result["source"], {"provider": "OpenWeatherMap", "cached": False}
        )
        self.assertEqual(result["sun"]["sunrise"], _to_iso_utc(raw["sys"]["sunrise"]))
        self.assertEqual(result["sun"]["sunset"], _to_iso_utc(raw["sys"]["sunset"]))
        self.assertEqual(raw, original_raw)

    def test_current_weather_optional_fields_default_to_none(self):
        """Use None for optional wind, visibility, and sun values when absent."""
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

    def test_current_weather_invalid_payloads_raise_bad_response(self):
        """Convert missing, empty, and wrongly typed required fields uniformly."""
        city = _make_city()
        bad_cases = [
            ("missing_weather", lambda d: d.pop("weather", None)),
            ("empty_weather", lambda d: d.__setitem__("weather", [])),
            ("missing_main", lambda d: d.pop("main", None)),
            ("empty_main", lambda d: d.pop("main", [])),
            ("wrong_type_main", lambda d: d.__setitem__("main", "not-a-dict")),
            ("missing_temp", lambda d: d["main"].pop("temp", None)),
            ("missing_temp_min", lambda d: d["main"].pop("temp_min", None)),
            ("missing_temp_max", lambda d: d["main"].pop("temp_max", None)),
            ("missing_weather_id", lambda d: d["weather"][0].pop("id", None)),
            ("missing_dt", lambda d: d.pop("dt", None)),
            ("missing_timezone", lambda d: d.pop("timezone", None)),
            ("wrong_type_dt", lambda d: d.__setitem__("dt", "not-a-timestamp")),
        ]

        for label, mutate in bad_cases:
            with self.subTest(case=label):
                payload = copy.deepcopy(self.raw_current)
                mutate(payload)
                with self.assertRaises(ProviderBadResponse) as etx:
                    normalize_current_weather(payload, city)
                self.assertEqual(
                    str(etx.exception), "Unexpected payload from weather provider"
                )

    def test_cached_flag_passed_through(self):
        """Preserve the caller's cache status in normalized source metadata."""
        city = _make_city()
        res_true = normalize_current_weather(
            copy.deepcopy(self.raw_current), city, cached=True
        )
        res_false = normalize_current_weather(
            copy.deepcopy(self.raw_current), city, cached=False
        )

        self.assertTrue(res_true["source"]["cached"])
        self.assertFalse(res_false["source"]["cached"])

    def test_forecast_full_fixture_order_keys_and_sun(self):
        """Normalize every forecast entry in order and place sun on the city."""
        city = _make_city(city_id=18147, name="Tehran", country="IR")
        raw = copy.deepcopy(self.raw_forecast)
        original_raw = copy.deepcopy(raw)

        result = normalize_forecast(raw, city, cached=True)

        self.assertEqual(len(result["items"]), len(raw["list"]))
        self.assertEqual(result["city"]["name"], "Tehran")
        self.assertEqual(result["city"]["timezone_offset"], raw["city"]["timezone"])
        self.assertEqual(
            result["city"]["sun"],
            {
                "sunrise": _to_iso_utc(raw["city"]["sunrise"]),
                "sunset": _to_iso_utc(raw["city"]["sunset"]),
            },
        )
        self.assertTrue(result["source"]["cached"])

        for idx, (entry, item) in enumerate(zip(raw["list"], result["items"])):
            with self.subTest(index=idx):
                self.assertEqual(item["timestamp"], _to_iso_utc(entry["dt"]))
                self.assertNotIn("sun", item)
                self.assertEqual(
                    set(item.keys()),
                    {
                        "timestamp",
                        "condition",
                        "temperature",
                        "atmosphere",
                        "wind",
                        "precipitation_probability",
                        "precipitation_mm",
                    },
                )
        self.assertEqual(raw, original_raw)

    def test_forecast_precipitation_and_missing_sun_and_empty_list(self):
        """Normalize precipitation defaults, absent sun values, and no entries."""
        city = _make_city()
        base_payload = {
            "city": {"timezone": 3600},
            "list": [
                {
                    "dt": 1733386800,
                    "weather": [
                        {
                            "id": 500,
                            "main": "Rain",
                            "description": "light rain",
                            "icon": "10d",
                        }
                    ],
                    "main": {
                        "temp": 12.0,
                        "feels_like": 11.0,
                        "temp_min": 11.0,
                        "max": 13.0,
                        "temp_max": 13.0,
                        "humidity": 70,
                        "pressure": 1012,
                    },
                    "rain": {"3h": 1.236},
                    "snow": {"3h": None},
                    "pop": 0.6,
                },
                {
                    "dt": 1733397600,
                    "weather": [
                        {
                            "id": 800,
                            "main": "Clear",
                            "description": "clear sky",
                            "icon": "01d",
                        }
                    ],
                    "main": {
                        "temp": 14.0,
                        "feels_like": 14.0,
                        "temp_min": 13.0,
                        "max": 15.0,
                        "temp_max": 15.0,
                        "humidity": 50,
                        "pressure": 1016,
                    },
                },
            ],
        }

        res = normalize_forecast(base_payload, city)
        self.assertIsNone(res["city"]["sun"]["sunrise"])
        self.assertIsNone(res["city"]["sun"]["sunset"])

        first_item = res["items"][0]
        self.assertEqual(first_item["atmosphere"]["rain_mm"], 1.24)
        self.assertEqual(first_item["atmosphere"]["snow_mm"], 0.0)
        self.assertEqual(first_item["precipitation_probability"], 0.6)
        self.assertEqual(first_item["precipitation_mm"], 1.24)

        second_item = res["items"][1]
        self.assertEqual(second_item["atmosphere"]["rain_mm"], 0.0)
        self.assertEqual(second_item["atmosphere"]["snow_mm"], 0.0)
        self.assertEqual(second_item["precipitation_probability"], 0.0)
        self.assertEqual(second_item["precipitation_mm"], 0.0)

        empty_list_payload = {"city": {"timezone": 0}, "list": []}
        empty_res = normalize_forecast(empty_list_payload, city)
        self.assertEqual(empty_res["items"], [])

    def test_forecast_missing_timezone_and_invalid_payloads_raise_bad_response(self):
        """Reject absent timezone and malformed forecast structure consistently."""
        city = _make_city()
        bad_cases = [
            ("missing_city_timezone", lambda d: d["city"].pop("timezone", None)),
            ("missing_city", lambda d: d.pop("city", None)),
            ("missing_list", lambda d: d.pop("list", None)),
            ("missing_entry_dt", lambda d: d["list"][0].pop("dt", None)),
            ("missing_entry_main", lambda d: d["list"][0].pop("main", None)),
            ("empty_entry_weather", lambda d: d["list"][0].__setitem__("weather", [])),
        ]

        for label, mutate in bad_cases:
            with self.subTest(case=label):
                payload = copy.deepcopy(self.raw_forecast)
                mutate(payload)
                with self.assertRaises(ProviderBadResponse) as ctx:
                    normalize_forecast(payload, city)
                self.assertEqual(
                    str(ctx.exception),
                    "Unexpected forecast payload from weather provider",
                )
