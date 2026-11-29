from .client import get_weather_client
from .normalizers import normalize_current_weather


def get_current_weather(city):
    raw = get_weather_client().get_current_weather(lat=city.lat, lon=city.lon)

    return normalize_current_weather(raw, city)
