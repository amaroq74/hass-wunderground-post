"""Tests for reading and converting the weather sensors."""

import logging

import pytest

from custom_components.wunderground_post.const import FIELDS
from custom_components.wunderground_post.weather import read_weather

from .conftest import WEATHER_VALUES, set_weather

SENSORS = {field: f"sensor.test_{field}" for field in FIELDS}


async def test_read_weather_plain(hass):
    set_weather(hass)
    assert read_weather(hass, SENSORS, set()) == {
        field: float(value) for field, (value, _) in WEATHER_VALUES.items()
    }


@pytest.mark.parametrize(
    ("field", "value", "unit", "expected"),
    [
        ("temperature", "20", "°C", 68.0),
        ("dew_point", "10", "°C", 50.0),
        ("wind_speed", "10", "km/h", 6.2137),
        ("wind_gust", "5", "m/s", 11.1847),
        ("rain_day", "25.4", "mm", 1.0),
        ("rain_hour", "2.54", "mm/h", 0.1),
        ("rain_hour", "0.3", "in", 0.3),
        ("pressure", "1013.25", "hPa", 29.9213),
        ("pressure", "29.5", "inHg", 29.5),
    ],
)
async def test_conversions(hass, field, value, unit, expected):
    hass.states.async_set("sensor.x", value, {"unit_of_measurement": unit})
    result = read_weather(hass, {field: "sensor.x"}, set())
    assert result[field] == pytest.approx(expected, abs=1e-3)


async def test_unknown_unit_taken_as_is(hass, caplog):
    hass.states.async_set("sensor.rate", "0.12", {"unit_of_measurement": "INPH"})
    hass.states.async_set("sensor.dir", "90", {"unit_of_measurement": "Deg"})
    sensors = {"rain_hour": "sensor.rate", "wind_direction": "sensor.dir"}
    warned: set[str] = set()
    with caplog.at_level(logging.WARNING):
        assert read_weather(hass, sensors, warned) == {
            "rain_hour": 0.12,
            "wind_direction": 90.0,
        }
        read_weather(hass, sensors, warned)
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "sensor.rate" in warnings[0].getMessage()


@pytest.mark.parametrize("state", ["unavailable", "unknown", "abc", "nan", "inf"])
async def test_non_numeric_and_non_finite_omitted(hass, state):
    set_weather(hass)
    hass.states.async_set("sensor.test_temperature", state)
    result = read_weather(hass, SENSORS, set())
    assert "temperature" not in result
    assert "humidity" in result


async def test_missing_entity_omitted(hass):
    assert read_weather(hass, {"temperature": "sensor.nope"}, set()) == {}


async def test_unconfigured_fields_omitted(hass):
    set_weather(hass)
    sensors = {"temperature": "sensor.test_temperature", "humidity": ""}
    assert read_weather(hass, sensors, set()) == {"temperature": 68.0}
