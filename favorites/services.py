from django.conf import settings


def evaluate_temperature_alert(temperature_c: float) -> str | None:
    freezing_c = getattr(settings, "WEATHER_ALERT_FREEZING_C", 0.0)
    heat_c = getattr(settings, "WEATHER_ALERT_HEAT_C", 30.0)

    if temperature_c <= freezing_c:
        return "cold"
    if temperature_c >= heat_c:
        return "heat"

    return None
