"""Tests for the poster: interval, trigger sensor and minimum gap."""

import logging
from datetime import timedelta
from unittest.mock import patch

import pytest

from custom_components.wunderground_post.const import CONF_TRIGGER
from custom_components.wunderground_post.poster import Poster

from .conftest import (
    DEFAULT_OPTIONS,
    STATION,
    advance,
    mock_wu,
    sent_params,
    set_weather,
)


@pytest.fixture
async def poster(hass, aioclient_mock):
    """A started poster with plain weather and a WU that replies success."""
    mock_wu(aioclient_mock)
    set_weather(hass)
    posters = []

    def factory(**overrides):
        p = Poster(hass, STATION, DEFAULT_OPTIONS | overrides)
        p.start()
        posters.append(p)
        return p

    yield factory
    for p in posters:
        p.stop()


async def direction(hass, value):
    hass.states.async_set(
        "sensor.test_wind_direction", value, {"unit_of_measurement": "°"}
    )
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_nothing_at_start(hass, aioclient_mock, poster):
    poster()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert aioclient_mock.call_count == 0


async def test_interval_posts(hass, aioclient_mock, poster, freezer):
    p = poster()
    await advance(hass, freezer, 60)
    assert aioclient_mock.call_count == 1
    params = sent_params(aioclient_mock)[0]
    assert params["ID"] == STATION
    assert params["tempf"] == "68.0"
    assert params["windgustmph"] == "10.0"
    assert params["rtfreq"] == "5"
    assert p.last_result.trigger == "interval"
    assert p.last_result.ok
    await advance(hass, freezer, 60)
    assert aioclient_mock.call_count == 2


async def test_trigger_posts_after_settle(hass, aioclient_mock, poster, freezer):
    p = poster()
    await direction(hass, "12")
    assert aioclient_mock.call_count == 0
    await advance(hass, freezer, 1)
    assert aioclient_mock.call_count == 1
    assert sent_params(aioclient_mock)[0]["winddir"] == "12"
    assert p.last_result.trigger == "sensor"


async def test_waits_for_values_from_same_packet(hass, aioclient_mock, poster, freezer):
    poster(**{CONF_TRIGGER: "sensor.test_wind_gust"})
    hass.states.async_set("sensor.test_wind_gust", "12", {"unit_of_measurement": "mph"})
    await hass.async_block_till_done(wait_background_tasks=True)
    await advance(hass, freezer, 0.2)
    hass.states.async_set("sensor.test_wind_speed", "7", {"unit_of_measurement": "mph"})
    await advance(hass, freezer, 1)
    assert aioclient_mock.call_count == 1
    params = sent_params(aioclient_mock)[0]
    assert params["windgustmph"] == "12.0"
    assert params["windspeedmph"] == "7.0"


async def test_gust_change_does_not_trigger_by_default(
    hass, aioclient_mock, poster, freezer
):
    poster()
    hass.states.async_set("sensor.test_wind_gust", "30", {"unit_of_measurement": "mph"})
    await advance(hass, freezer, 2)
    assert aioclient_mock.call_count == 0


async def test_attribute_only_and_unavailable_ignored(
    hass, aioclient_mock, poster, freezer
):
    poster()
    hass.states.async_set(
        "sensor.test_wind_direction", "180", {"unit_of_measurement": "°", "x": 1}
    )
    await direction(hass, "unavailable")
    await advance(hass, freezer, 2)
    assert aioclient_mock.call_count == 0


async def test_burst_coalesces_to_one_post(hass, aioclient_mock, poster, freezer):
    poster()
    await direction(hass, "11")
    await advance(hass, freezer, 1)  # t=1: posts
    assert aioclient_mock.call_count == 1
    for value in ("12", "13", "14"):
        await advance(hass, freezer, 0.3)
        await direction(hass, value)
    await advance(hass, freezer, 1)  # t=2.9: request held until the gap ends at t=6
    assert aioclient_mock.call_count == 1
    await advance(hass, freezer, 5)
    assert aioclient_mock.call_count == 2
    assert sent_params(aioclient_mock)[1]["winddir"] == "14"
    await advance(hass, freezer, 10)
    assert aioclient_mock.call_count == 2


async def test_gap_applies_to_interval_tick(hass, aioclient_mock, poster, freezer):
    poster()
    await advance(hass, freezer, 56)
    await direction(hass, "11")
    await advance(hass, freezer, 1)  # t=57: posts
    assert aioclient_mock.call_count == 1
    await advance(hass, freezer, 3)  # t=60: tick held until t=62
    assert aioclient_mock.call_count == 1
    await advance(hass, freezer, 1)
    assert aioclient_mock.call_count == 1
    await advance(hass, freezer, 1.5)
    assert aioclient_mock.call_count == 2


async def test_explicit_trigger_sensor(hass, aioclient_mock, poster, freezer):
    hass.states.async_set("sensor.other", "1")
    poster(**{CONF_TRIGGER: "sensor.other"})
    await direction(hass, "11")
    await advance(hass, freezer, 2)
    assert aioclient_mock.call_count == 0
    hass.states.async_set("sensor.other", "2")
    await advance(hass, freezer, 1)
    assert aioclient_mock.call_count == 1


async def test_disabled_blocks_timer_and_sensor_not_button(
    hass, aioclient_mock, poster, freezer
):
    p = poster()
    p.enabled = False
    await direction(hass, "11")
    await advance(hass, freezer, 60)
    assert aioclient_mock.call_count == 0
    p.request("button")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert aioclient_mock.call_count == 1
    assert p.last_result.trigger == "button"


async def test_no_weather_data(hass, aioclient_mock, poster, freezer):
    p = poster()
    for entity_id in hass.states.async_entity_ids("sensor"):
        hass.states.async_set(entity_id, "unavailable")
    await advance(hass, freezer, 60)
    assert aioclient_mock.call_count == 0
    assert p.last_result.ok is False
    assert p.last_result.error == "no weather data"


async def test_failure_recorded_and_logged_once(
    hass, aioclient_mock, poster, freezer, caplog
):
    aioclient_mock.clear_requests()
    mock_wu(aioclient_mock, "bad")
    p = poster()
    with caplog.at_level(logging.DEBUG):
        await advance(hass, freezer, 60)
        await advance(hass, freezer, 60)
    assert p.last_result.ok is False
    assert p.last_result.error == "unexpected reply: bad"
    warnings = [
        r
        for r in caplog.records
        if r.levelno == logging.WARNING and r.name.startswith("custom_components")
    ]
    assert len(warnings) == 1
    assert "secretkey" not in caplog.text
    aioclient_mock.clear_requests()
    mock_wu(aioclient_mock)
    await advance(hass, freezer, 60)
    assert p.last_result.ok


async def test_stop_cancels_pending(hass, aioclient_mock, poster, freezer):
    p = poster()
    await direction(hass, "11")
    await advance(hass, freezer, 1)
    assert aioclient_mock.call_count == 1
    await direction(hass, "12")  # waiting to settle
    p.stop()
    await advance(hass, freezer, 10)
    assert aioclient_mock.call_count == 1


async def test_stop_cancels_held_request(hass, aioclient_mock, poster, freezer):
    p = poster()
    await direction(hass, "11")
    await advance(hass, freezer, 1)
    await direction(hass, "12")
    await advance(hass, freezer, 1)  # settled, held for the gap
    p.stop()
    await advance(hass, freezer, 10)
    assert aioclient_mock.call_count == 1


async def test_listener_called(hass, aioclient_mock, poster, freezer):
    p = poster()
    calls = []
    remove = p.add_listener(lambda: calls.append(1))
    await advance(hass, freezer, 60)
    assert calls == [1]
    remove()
    await advance(hass, freezer, 60)
    assert calls == [1]


async def test_clock_step_back_does_not_block(hass, aioclient_mock, poster, freezer):
    p = poster()
    p.request("button")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert aioclient_mock.call_count == 1
    freezer.tick(timedelta(hours=-1))
    await direction(hass, "11")
    await advance(hass, freezer, 1)  # settled; held one gap, not one hour
    await advance(hass, freezer, 6)
    assert aioclient_mock.call_count == 2


async def test_unexpected_error_recorded(hass, aioclient_mock, poster, freezer):
    p = poster()
    with patch(
        "custom_components.wunderground_post.poster.upload",
        side_effect=RuntimeError("boom"),
    ):
        await advance(hass, freezer, 60)
    assert p.last_result.ok is False
    assert p.last_result.error == "internal error: RuntimeError"
    await advance(hass, freezer, 60)
    assert p.last_result.ok
