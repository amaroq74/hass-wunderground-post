"""Shared fixtures and helpers."""

from datetime import timedelta
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.wunderground_post.const import (
    CONF_INTERVAL,
    CONF_MIN_GAP,
    CONF_STATION_ID,
    CONF_STATION_KEY,
    CONF_TRIGGER,
    DOMAIN,
    FIELDS,
)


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


DEFAULT_OPTIONS: dict[str, Any] = {
    CONF_STATION_KEY: KEY,
    CONF_INTERVAL: 60,
    CONF_MIN_GAP: 5,
    CONF_TRIGGER: "",
    **SENSOR_OPTIONS,
}


def make_entry(**overrides: Any) -> MockConfigEntry:
    """Return a config entry for the test station."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"Weather Underground {STATION}",
        data={CONF_STATION_ID: STATION},
        options=DEFAULT_OPTIONS | overrides,
        unique_id=STATION,
    )


async def setup_entry(hass: HomeAssistant, **overrides: Any) -> MockConfigEntry:
    """Add and set up a config entry for the test station."""
    entry = make_entry(**overrides)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def advance(hass: HomeAssistant, freezer, seconds: float) -> None:
    """Move the clock forward and run every timer that is due."""
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
