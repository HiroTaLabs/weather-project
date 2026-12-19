"""User preference helpers for weather responses."""

from accounts.models import Profile

from .units import UnitSystem


def resolve_unit_system(request, requested_units):
    """Choose the unit system for a response.

    Priority: the ``units`` query parameter, then the user's profile
    preference, then metric.
    """
    if requested_units:
        return requested_units

    profile = getattr(request.user, "profile", None)
    if profile and profile.preferred_units == Profile.TemperatureUnit.FAHRENHEIT:
        return UnitSystem.IMPERIAL

    return UnitSystem.METRIC
