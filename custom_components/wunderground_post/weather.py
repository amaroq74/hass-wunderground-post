"""Read Home Assistant sensors and convert them to WU units."""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping

from homeassistant.const import (
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfLength,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
    UnitOfVolumetricFlux,
)
from homeassistant.core import HomeAssistant
from homeassistant.util.unit_conversion import (
    BaseUnitConverter,
    DistanceConverter,
    PressureConverter,
    SpeedConverter,
    TemperatureConverter,
)

from .const import FIELDS

_LOGGER = logging.getLogger(__name__)

# field -> (converter, WU unit); fields not listed take the value as is.
_CONVERSIONS: dict[str, tuple[type[BaseUnitConverter], str]] = {
    "wind_speed": (SpeedConverter, UnitOfSpeed.MILES_PER_HOUR),
    "wind_gust": (SpeedConverter, UnitOfSpeed.MILES_PER_HOUR),
    "temperature": (TemperatureConverter, UnitOfTemperature.FAHRENHEIT),
    "dew_point": (TemperatureConverter, UnitOfTemperature.FAHRENHEIT),
    "rain_day": (DistanceConverter, UnitOfLength.INCHES),
    "pressure": (PressureConverter, UnitOfPressure.INHG),
}


def _converter(
    field: str, unit: str | None
) -> tuple[type[BaseUnitConverter], str] | None:
    """Return the converter and target unit for a field, or None."""
    if field == "rain_hour":
        # A rain amount, or a rain rate taken as the amount in the last hour.
        if unit in DistanceConverter.VALID_UNITS:
            return DistanceConverter, UnitOfLength.INCHES
        return SpeedConverter, UnitOfVolumetricFlux.INCHES_PER_HOUR
    return _CONVERSIONS.get(field)


def _read_field(
    hass: HomeAssistant, field: str, entity_id: str, warned: set[str]
) -> float | None:
    state = hass.states.get(entity_id)
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return None
    try:
        value = float(state.state)
    except TypeError, ValueError:
        return None
    if not math.isfinite(value):
        return None

    conversion = _converter(field, state.attributes.get("unit_of_measurement"))
    if conversion is None:
        return value
    converter, target = conversion
    unit = state.attributes.get("unit_of_measurement")
    if unit is None or unit not in converter.VALID_UNITS:
        if entity_id not in warned:
            warned.add(entity_id)
            _LOGGER.warning(
                "%s has unit %r that cannot be converted for %s; using the value as %s",
                entity_id,
                unit,
                field,
                target,
            )
        return value
    converted = converter.convert(value, unit, target)
    return converted if math.isfinite(converted) else None


def read_weather(
    hass: HomeAssistant, sensors: Mapping[str, str], warned: set[str]
) -> dict[str, float]:
    """Read the configured sensors into field -> value in WU units."""
    values: dict[str, float] = {}
    for field in FIELDS:
        entity_id = sensors.get(field)
        if not entity_id:
            continue
        value = _read_field(hass, field, entity_id, warned)
        if value is not None:
            values[field] = value
    return values
