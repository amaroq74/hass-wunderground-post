"""Tests for a station key that Weather Underground rejects."""

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMockResponse,
)

from custom_components.wunderground_post.const import DOMAIN
from custom_components.wunderground_post.wu import URL

from .conftest import (
    KEY,
    advance,
    mock_wu,
    sent_params,
    set_weather,
    setup_entry,
)

INVALID = "INVALIDPASSWORDID|Password or key and/or id are incorrect"
BUTTON = "button.weather_underground_ktest123_post_now"
LAST_POST = "sensor.weather_underground_ktest123_last_post"


def reauth_flows(hass):
    """Return the reauth flows in progress for this integration."""
    return [
        flow
        for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
        if flow["context"]["source"] == SOURCE_REAUTH
    ]


@pytest.fixture
async def rejected(hass, aioclient_mock, freezer):
    """An entry whose first post was answered with a rejected key."""
    mock_wu(aioclient_mock, INVALID)
    set_weather(hass)
    entry = await setup_entry(hass)
    await advance(hass, freezer, 60)
    assert aioclient_mock.call_count == 1
    return entry


async def submit(hass, key):
    """Enter a key in the open reauth form."""
    flow_id = reauth_flows(hass)[0]["flow_id"]
    result = await hass.config_entries.flow.async_configure(
        flow_id, {"station_key": key}
    )
    await hass.async_block_till_done()
    return result


async def test_rejected_key_starts_one_reauth(hass, rejected):
    flows = reauth_flows(hass)
    assert len(flows) == 1
    assert flows[0]["step_id"] == "reauth_confirm"
    assert flows[0]["context"]["entry_id"] == rejected.entry_id
    assert rejected.state is ConfigEntryState.LOADED
    result = hass.states.get(LAST_POST).attributes["result"]
    assert result == "invalid station ID or key"


async def test_rejected_key_stops_timer_and_trigger(
    hass, aioclient_mock, freezer, rejected
):
    await advance(hass, freezer, 60)
    hass.states.async_set("sensor.test_wind_direction", "30")
    await advance(hass, freezer, 2)
    await advance(hass, freezer, 60)
    assert aioclient_mock.call_count == 1
    assert len(reauth_flows(hass)) == 1


async def test_rejected_key_drops_waiting_requests(hass, aioclient_mock, freezer):
    set_weather(hass)
    entry = await setup_entry(hass)
    poster = entry.runtime_data

    async def reject(method, url, data):
        # Both a held request and a settling trigger exist when WU answers.
        poster.request("sensor")
        hass.states.async_set("sensor.test_wind_direction", "30")
        return response

    response = AiohttpClientMockResponse("get", URL, text=INVALID)
    aioclient_mock.get(URL, side_effect=reject)
    poster.request("button")
    await hass.async_block_till_done(wait_background_tasks=True)
    await advance(hass, freezer, 10)
    await advance(hass, freezer, 60)
    assert aioclient_mock.call_count == 1


async def test_rejected_key_button_raises(hass, aioclient_mock, freezer, rejected):
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            "button", "press", {"entity_id": BUTTON}, blocking=True
        )
    assert err.value.translation_key == "key_rejected"
    await advance(hass, freezer, 10)
    assert aioclient_mock.call_count == 1


async def test_other_errors_keep_posting(hass, aioclient_mock, freezer):
    mock_wu(aioclient_mock, status=500)
    set_weather(hass)
    await setup_entry(hass)
    await advance(hass, freezer, 60)
    await advance(hass, freezer, 60)
    assert aioclient_mock.call_count == 2
    assert reauth_flows(hass) == []


async def test_reauth_new_key_resumes_posting(hass, aioclient_mock, freezer, rejected):
    before = dict(rejected.options)
    aioclient_mock.clear_requests()
    mock_wu(aioclient_mock)
    result = await submit(hass, "newkey")
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert dict(rejected.options) == before | {"station_key": "newkey"}
    assert reauth_flows(hass) == []
    await advance(hass, freezer, 60)
    params = sent_params(aioclient_mock)
    assert [p["PASSWORD"] for p in params] == ["newkey", "newkey"]
    assert params[1]["tempf"] == "68.0"


@pytest.mark.parametrize(
    ("reply", "error"),
    [({"text": INVALID}, "invalid_auth"), ({"status": 500}, "cannot_connect")],
)
async def test_reauth_errors_then_success(hass, aioclient_mock, rejected, reply, error):
    aioclient_mock.clear_requests()
    mock_wu(aioclient_mock, **reply)
    result = await submit(hass, "badkey")
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}
    assert rejected.options["station_key"] == KEY
    aioclient_mock.clear_requests()
    mock_wu(aioclient_mock)
    result = await submit(hass, "newkey")
    assert result["reason"] == "reauth_successful"


async def test_options_key_change_ends_reauth(hass, aioclient_mock, freezer, rejected):
    aioclient_mock.clear_requests()
    mock_wu(aioclient_mock)
    data = {k: v for k, v in rejected.options.items() if v != ""}
    data |= {"interval": {"minutes": 1}, "station_key": "newkey"}
    result = await hass.config_entries.options.async_init(rejected.entry_id)
    await hass.config_entries.options.async_configure(result["flow_id"], data)
    await hass.async_block_till_done()
    assert reauth_flows(hass) == []
    await advance(hass, freezer, 60)
    assert sent_params(aioclient_mock)[-1]["PASSWORD"] == "newkey"
