from .units import UnitSystem

from accounts.models import Profile


def resolve_unit_system(request, requested_units):
    """Choose the unit system for a response.

    Priority: the ``units`` query parameter, then the user's profile
    preference, then metric.

    Args:
        request: The current request. Its user may be anonymous.
        requested_units: The validated ``units`` query value, or ``None``.

    Returns:
        A ``UnitSystem`` value.
    """

    if requested_units:
        return requested_units

    profile = getattr(request.user, "profile", None)
    if profile and profile.preferred_units == Profile.TemperatureUnit.FAHRENHEIT:
        return UnitSystem.IMPERIAL

    return UnitSystem.METRIC
