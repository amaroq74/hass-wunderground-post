"""Tests for setting up and unloading an entry."""

from homeassistant.config_entries import ConfigEntryState

from .conftest import advance, mock_wu, set_weather, setup_entry

ENTITIES = (
    "switch.weather_underground_ktest123_uploads",
    "sensor.weather_underground_ktest123_last_post",
    "button.weather_underground_ktest123_post_now",
)


async def test_setup_and_unload(hass, aioclient_mock, freezer):
    mock_wu(aioclient_mock)
    set_weather(hass)
    entry = await setup_entry(hass)
    assert entry.state is ConfigEntryState.LOADED
    for entity_id in ENTITIES:
        assert hass.states.get(entity_id) is not None, entity_id
    assert aioclient_mock.call_count == 0

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    await advance(hass, freezer, 120)
    hass.states.async_set("sensor.test_wind_direction", "30")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert aioclient_mock.call_count == 0
