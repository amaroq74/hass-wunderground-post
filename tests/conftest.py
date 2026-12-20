"""Shared fixtures and helpers."""

import pytest
from homeassistant.core import HomeAssistant

from custom_components.wunderground_post.const import FIELDS


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Let Home Assistant load this integration in every test."""


STATION = "KTEST123"
KEY = "secretkey"


def mock_wu(aioclient_mock, text: str = "success", **kwargs) -> None:
    """Answer WU uploads with the given reply."""
    from custom_components.wunderground_post.wu import URL

    aioclient_mock.get(URL, text=text, **kwargs)


def sent_params(aioclient_mock) -> list[dict[str, str]]:
    """Return the query of each upload made so far."""
    return [dict(call[1].query) for call in aioclient_mock.mock_calls]


SENSOR_OPTIONS = {f"sensor_{field}": f"sensor.test_{field}" for field in FIELDS}

WEATHER_VALUES = {
    "wind_direction": ("180", "°"),
    "wind_speed": ("5", "mph"),
    "wind_gust": ("10", "mph"),
    "temperature": ("68", "°F"),
    "rain_hour": ("0", "in/h"),
    "rain_day": ("0.2", "in"),
    "humidity": ("50", "%"),
    "pressure": ("29.92", "inHg"),
    "dew_point": ("49", "°F"),
}


def set_weather(hass: HomeAssistant) -> None:
    """Set the nine test sensors to plain values in WU units."""
    for field, (value, unit) in WEATHER_VALUES.items():
        hass.states.async_set(
            f"sensor.test_{field}", value, {"unit_of_measurement": unit}
        )
