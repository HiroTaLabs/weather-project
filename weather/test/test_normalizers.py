import json
from pathlib import Path
from types import SimpleNamespace
from django.test import SimpleTestCase

from .base import NoNetworkMixin
from weather.normalizers import (
    _to_iso_utc,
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
        self.raw_current = _load_fixture("forecast.json")

    def test_to_iso_utc_epoch_zero(self):
        self.assertEqual(_to_iso_utc(0), "1970-01-01T00:00:00Z")
        self.assertTrue(_to_iso_utc(0).endswith("Z"))
        self.assertNotIn("+00:00", _to_iso_utc(0))
