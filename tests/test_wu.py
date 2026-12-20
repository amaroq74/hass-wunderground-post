"""Tests for WU value formatting and query parameters."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from custom_components.wunderground_post.wu import (
    build_params,
    format_fields,
    normalize_station_id,
)


def test_normalize_station_id():
    assert normalize_station_id(" ktest123 ") == "KTEST123"
    for bad in ("", "K TEST", "K-TEST"):
        with pytest.raises(ValueError):
            normalize_station_id(bad)


def test_format_fields_full():
    result = format_fields(
        {
            "wind_direction": 219.6,
            "wind_speed": 4.44,
            "wind_gust": 10.66,
            "temperature": 58.43,
            "rain_hour": 0.014,
            "rain_day": 0.123,
            "humidity": 87.4,
            "pressure": 29.921,
            "dew_point": 54.06,
        }
    )
    expected = {
        "winddir": "220",
        "windspeedmph": "4.4",
        "windgustmph": "10.7",
        "tempf": "58.4",
        "rainin": "0.01",
        "dailyrainin": "0.12",
        "humidity": "87",
        "baromin": "29.92",
        "dewptf": "54.1",
    }
    assert result == expected
    assert list(result) == list(expected)


@pytest.mark.parametrize(
    ("field", "value", "param", "text"),
    [
        ("wind_direction", 361, "winddir", "360"),
        ("wind_direction", -1, "winddir", "0"),
        ("humidity", 100.4, "humidity", "100"),
        ("humidity", -2, "humidity", "0"),
        ("wind_speed", -0.3, "windspeedmph", "0.0"),
        ("rain_day", -0.01, "dailyrainin", "0.00"),
        ("temperature", -12.34, "tempf", "-12.3"),
        ("temperature", -0.04, "tempf", "0.0"),
    ],
)
def test_format_fields_clamps(field, value, param, text):
    assert format_fields({field: value}) == {param: text}


def test_format_fields_skips_missing():
    assert format_fields({"temperature": 50}) == {"tempf": "50.0"}
    assert format_fields({}) == {}


def test_build_params():
    expected = {
        "ID": "KTEST123",
        "PASSWORD": "secretkey",
        "action": "updateraw",
        "dateutc": "2026-12-19 20:01:02",
        "softwaretype": "HomeAssistant-wunderground_post-0.1.1",
        "realtime": "1",
        "rtfreq": "5",
        "tempf": "50.0",
    }
    now = datetime(2026, 12, 19, 20, 1, 2, tzinfo=UTC)
    assert build_params("KTEST123", "secretkey", {"tempf": "50.0"}, 5, now) == expected
    local = now.astimezone(timezone(timedelta(hours=-8)))
    assert (
        build_params("KTEST123", "secretkey", {"tempf": "50.0"}, 5, local) == expected
    )
