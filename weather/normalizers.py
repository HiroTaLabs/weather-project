from .exceptions import ProviderBadResponse


def normalize_current_weather(raw, city):
    try:
        return {
            "city": {"id": city.id, "name": city.name, "country": city.country},
            "temper": raw["main"]["temp"],
            "humidity": raw["humidity"],
            "condition": raw["weather"][0]["main"],
            "observed_at": raw["dt"],
        }
    except (KeyError, IndexError, TypeError):
        raise ProviderBadResponse("Unexpected payload from weather provider") from None
