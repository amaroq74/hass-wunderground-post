"""Tests for the setup and options forms."""

from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType

from custom_components.wunderground_post.const import DOMAIN

from .conftest import (
    KEY,
    advance,
    make_entry,
    mock_wu,
    sent_params,
    set_weather,
    setup_entry,
)

SETUP = "custom_components.wunderground_post.async_setup_entry"
INVALID = "INVALIDPASSWORDID|Password or key and/or id are incorrect"

CREDENTIALS = {"station_id": " ktest123 ", "station_key": KEY}
SETTINGS = {
    "interval": {"minutes": 1},
    "min_gap": 5,
    "sensor_temperature": "sensor.test_temperature",
    "sensor_wind_gust": "sensor.test_wind_gust",
}


async def start(hass):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )


async def configure(hass, flow_id, data):
    return await hass.config_entries.flow.async_configure(flow_id, data)


async def test_full_flow(hass, aioclient_mock):
    mock_wu(aioclient_mock)
    result = await start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    result = await configure(hass, result["flow_id"], CREDENTIALS)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "settings"
    with patch(SETUP, return_value=True):
        result = await configure(hass, result["flow_id"], SETTINGS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Weather Underground KTEST123"
    assert result["data"] == {"station_id": "KTEST123"}
    options = result["options"]
    assert options["station_key"] == KEY
    assert options["interval"] == 60
    assert options["min_gap"] == 5
    assert options["trigger_sensor"] == ""
    assert options["sensor_temperature"] == "sensor.test_temperature"
    assert options["sensor_dew_point"] == ""
    assert result["result"].unique_id == "KTEST123"
    params = sent_params(aioclient_mock)
    assert len(params) == 1
    assert params[0]["ID"] == "KTEST123"
    assert params[0]["PASSWORD"] == KEY
    assert "tempf" not in params[0]


async def _credentials_error(hass, aioclient_mock, error, **reply):
    mock_wu(aioclient_mock, **reply)
    result = await start(hass)
    result = await configure(hass, result["flow_id"], CREDENTIALS)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": error}
    aioclient_mock.clear_requests()
    mock_wu(aioclient_mock)
    result = await configure(hass, result["flow_id"], CREDENTIALS)
    assert result["step_id"] == "settings"


async def test_invalid_auth(hass, aioclient_mock):
    await _credentials_error(hass, aioclient_mock, "invalid_auth", text=INVALID)


async def test_cannot_connect_http(hass, aioclient_mock):
    await _credentials_error(hass, aioclient_mock, "cannot_connect", status=500)


async def test_cannot_connect_timeout(hass, aioclient_mock):
    await _credentials_error(hass, aioclient_mock, "cannot_connect", exc=TimeoutError())


async def test_invalid_station_id(hass, aioclient_mock):
    mock_wu(aioclient_mock)
    result = await start(hass)
    result = await configure(
        hass, result["flow_id"], {"station_id": "K TEST", "station_key": KEY}
    )
    assert result["errors"] == {"station_id": "invalid_station_id"}
    assert aioclient_mock.call_count == 0


async def test_duplicate_station_any_case(hass, aioclient_mock):
    mock_wu(aioclient_mock)
    make_entry().add_to_hass(hass)
    result = await start(hass)
    result = await configure(hass, result["flow_id"], CREDENTIALS)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert aioclient_mock.call_count == 0


async def test_invalid_interval(hass, aioclient_mock):
    mock_wu(aioclient_mock)
    result = await start(hass)
    result = await configure(hass, result["flow_id"], CREDENTIALS)
    result = await configure(
        hass, result["flow_id"], SETTINGS | {"interval": {"seconds": 10}}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"interval": "invalid_interval"}


async def _options(hass, entry, data):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(result["flow_id"], data)
    await hass.async_block_till_done()
    return result


def _current(entry, **changes):
    """The options form filled in with the entry's values, plus changes."""
    options = dict(entry.options)
    data = {k: v for k, v in options.items() if v != ""}
    data["interval"] = {"seconds": options["interval"]}
    return data | changes


async def test_options_flow_reloads(hass, aioclient_mock):
    mock_wu(aioclient_mock)
    entry = await setup_entry(hass)
    old_poster = entry.runtime_data
    result = await _options(hass, entry, _current(entry, min_gap=10))
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["min_gap"] == 10
    assert entry.options["station_key"] == KEY
    assert entry.runtime_data is not old_poster
    assert aioclient_mock.call_count == 0


async def test_options_key_change_validated(hass, aioclient_mock):
    mock_wu(aioclient_mock, INVALID)
    entry = await setup_entry(hass)
    result = await _options(hass, entry, _current(entry, station_key="newkey"))
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}
    aioclient_mock.clear_requests()
    mock_wu(aioclient_mock)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], _current(entry, station_key="newkey")
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["station_key"] == "newkey"
    assert sent_params(aioclient_mock)[0]["PASSWORD"] == "newkey"


async def test_options_clear_sensor(hass, aioclient_mock, freezer):
    mock_wu(aioclient_mock)
    set_weather(hass)
    entry = await setup_entry(hass)
    data = _current(entry)
    del data["sensor_dew_point"]
    result = await _options(hass, entry, data)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["sensor_dew_point"] == ""
    await advance(hass, freezer, 60)
    params = sent_params(aioclient_mock)[-1]
    assert "dewptf" not in params
    assert params["tempf"] == "68.0"
