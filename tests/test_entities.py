"""Tests for the uploads switch, last-post sensor and post-now button."""

from homeassistant.core import State
from pytest_homeassistant_custom_component.common import mock_restore_cache

from .conftest import KEY, advance, mock_wu, set_weather, setup_entry

SWITCH = "switch.weather_underground_ktest123_uploads"
SENSOR = "sensor.weather_underground_ktest123_last_post"
BUTTON = "button.weather_underground_ktest123_post_now"


async def test_switch_on_by_default(hass, aioclient_mock, freezer):
    mock_wu(aioclient_mock)
    set_weather(hass)
    await setup_entry(hass)
    assert hass.states.get(SWITCH).state == "on"
    await advance(hass, freezer, 60)
    assert aioclient_mock.call_count == 1


async def test_switch_off_stops_posts(hass, aioclient_mock, freezer):
    mock_wu(aioclient_mock)
    set_weather(hass)
    await setup_entry(hass)
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": SWITCH}, blocking=True
    )
    assert hass.states.get(SWITCH).state == "off"
    await advance(hass, freezer, 60)
    hass.states.async_set("sensor.test_wind_direction", "30")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert aioclient_mock.call_count == 0
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": SWITCH}, blocking=True
    )
    await advance(hass, freezer, 60)
    assert aioclient_mock.call_count == 1


async def test_switch_restores_off(hass, aioclient_mock, freezer):
    mock_wu(aioclient_mock)
    set_weather(hass)
    mock_restore_cache(hass, [State(SWITCH, "off")])
    await setup_entry(hass)
    assert hass.states.get(SWITCH).state == "off"
    await advance(hass, freezer, 60)
    assert aioclient_mock.call_count == 0


async def test_last_post_sensor(hass, aioclient_mock, freezer):
    mock_wu(aioclient_mock)
    set_weather(hass)
    entry = await setup_entry(hass)
    assert hass.states.get(SENSOR).state == "unknown"
    await advance(hass, freezer, 60)
    state = hass.states.get(SENSOR)
    poster = entry.runtime_data
    assert state.state == poster.last_result.time.replace(microsecond=0).isoformat()
    assert state.attributes["result"] == "ok"
    assert state.attributes["trigger"] == "interval"
    assert state.attributes["fields"]["tempf"] == "68.0"
    assert KEY not in str(state.attributes)


async def test_last_post_sensor_error(hass, aioclient_mock, freezer):
    mock_wu(aioclient_mock, "bad")
    set_weather(hass)
    await setup_entry(hass)
    await advance(hass, freezer, 60)
    assert hass.states.get(SENSOR).attributes["result"] == "unexpected reply: bad"


async def test_button_posts(hass, aioclient_mock):
    mock_wu(aioclient_mock)
    set_weather(hass)
    await setup_entry(hass)
    await hass.services.async_call(
        "button", "press", {"entity_id": BUTTON}, blocking=True
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert aioclient_mock.call_count == 1
    assert hass.states.get(SENSOR).attributes["trigger"] == "button"
