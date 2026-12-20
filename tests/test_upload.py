"""Tests for the WU upload."""

import aiohttp
import pytest
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.wunderground_post.wu import (
    URL,
    WuAuthError,
    WuError,
    upload,
)

from .conftest import KEY, STATION, mock_wu, sent_params

PARAMS = {"ID": STATION, "PASSWORD": KEY, "action": "updateraw", "tempf": "50.0"}


async def test_upload_success(hass, aioclient_mock):
    mock_wu(aioclient_mock, "success\n")
    await upload(async_get_clientsession(hass), PARAMS)
    assert sent_params(aioclient_mock) == [PARAMS]


async def test_upload_invalid_key(hass, aioclient_mock):
    mock_wu(aioclient_mock, "INVALIDPASSWORDID|Password or key and/or id are incorrect")
    with pytest.raises(WuAuthError):
        await upload(async_get_clientsession(hass), PARAMS)


async def test_upload_unexpected_reply(hass, aioclient_mock):
    mock_wu(aioclient_mock, "x" * 300)
    with pytest.raises(WuError) as err:
        await upload(async_get_clientsession(hass), PARAMS)
    assert not isinstance(err.value, WuAuthError)
    assert str(err.value) == "unexpected reply: " + "x" * 100


async def test_upload_http_error(hass, aioclient_mock):
    mock_wu(aioclient_mock, "oops", status=500)
    with pytest.raises(WuError, match="^HTTP 500$"):
        await upload(async_get_clientsession(hass), PARAMS)


async def test_upload_timeout(hass, aioclient_mock):
    mock_wu(aioclient_mock, exc=TimeoutError())
    with pytest.raises(WuError, match="^timeout$"):
        await upload(async_get_clientsession(hass), PARAMS)


@pytest.mark.parametrize(
    "exc",
    [
        aiohttp.ClientResponseError(
            None, (), status=400, message=f"bad {URL}?PASSWORD={KEY}"
        ),
        aiohttp.InvalidURL(f"{URL}?PASSWORD={KEY}"),
    ],
)
async def test_errors_never_contain_key(hass, aioclient_mock, caplog, exc):
    mock_wu(aioclient_mock, exc=exc)
    with pytest.raises(WuError) as err:
        await upload(async_get_clientsession(hass), PARAMS)
    assert str(err.value).startswith("connection error: ")
    assert KEY not in str(err.value)
    assert err.value.__cause__ is None
    assert err.value.__suppress_context__
    assert KEY not in caplog.text


@pytest.mark.parametrize("text", ["INVALIDPASSWORDID|unauthorized", ""])
async def test_upload_401_is_auth_error(hass, aioclient_mock, text):
    mock_wu(aioclient_mock, text, status=401)
    with pytest.raises(WuAuthError):
        await upload(async_get_clientsession(hass), PARAMS)


async def test_upload_undecodable_reply(hass, aioclient_mock):
    aioclient_mock.get(URL, content=b"\xffbad")
    with pytest.raises(WuError, match="^unexpected reply: \ufffdbad$"):
        await upload(async_get_clientsession(hass), PARAMS)
