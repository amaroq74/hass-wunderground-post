"""Weather Underground upload protocol. No Home Assistant imports."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Mapping
from datetime import UTC, datetime

import aiohttp

from .const import FIELDS, UPLOAD_TIMEOUT, VERSION

URL = "https://rtupdate.wunderground.com/weatherstation/updateweatherstation.php"

_STATION_ID = re.compile(r"^[A-Z0-9]{1,32}$")

# field -> (decimal places, lowest value, highest value)
_FORMATS: dict[str, tuple[int, float | None, float | None]] = {
    "wind_direction": (0, 0, 360),
    "wind_speed": (1, 0, None),
    "wind_gust": (1, 0, None),
    "temperature": (1, None, None),
    "rain_hour": (2, 0, None),
    "rain_day": (2, 0, None),
    "humidity": (0, 0, 100),
    "pressure": (2, None, None),
    "dew_point": (1, None, None),
}


class WuError(Exception):
    """An upload failed. The text is safe to log: it never holds the key."""


class WuAuthError(WuError):
    """WU rejected the station ID or key."""


def normalize_station_id(value: str) -> str:
    """Return the station ID stripped and uppercase, or raise ValueError."""
    station_id = value.strip().upper()
    if not _STATION_ID.match(station_id):
        raise ValueError("invalid station ID")
    return station_id


def _format(field: str, value: float) -> str:
    places, low, high = _FORMATS[field]
    value = round(value, places)
    if low is not None:
        value = max(low, value)
    if high is not None:
        value = min(high, value)
    value += 0.0  # turns -0.0 into 0.0
    if places == 0:
        return str(int(value))
    return f"{value:.{places}f}"


def format_fields(values: Mapping[str, float]) -> dict[str, str]:
    """Return WU query parameters for the fields present, in FIELDS order."""
    return {
        param: _format(field, values[field])
        for field, param in FIELDS.items()
        if field in values
    }


def build_params(
    station_id: str,
    key: str,
    fields: Mapping[str, str],
    rtfreq: int,
    now: datetime,
) -> dict[str, str]:
    """Return the full query for one upload."""
    return {
        "ID": station_id,
        "PASSWORD": key,
        "action": "updateraw",
        "dateutc": now.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S"),
        "softwaretype": f"HomeAssistant-wunderground_post-{VERSION}",
        "realtime": "1",
        "rtfreq": str(rtfreq),
        **fields,
    }


async def upload(
    session: aiohttp.ClientSession,
    params: Mapping[str, str],
    timeout: float = UPLOAD_TIMEOUT,
) -> None:
    """Send one upload; raise WuError unless WU replies success."""
    # aiohttp error text can include the URL with the key, so it is never used.
    try:
        async with asyncio.timeout(timeout):
            async with session.get(URL, params=params) as response:
                status = response.status
                body = (await response.text(errors="replace")).strip()
    except TimeoutError:
        raise WuError("timeout") from None
    except aiohttp.ClientError as err:
        raise WuError(f"connection error: {type(err).__name__}") from None

    if "INVALIDPASSWORDID" in body or status == 401:
        raise WuAuthError("invalid station ID or key")
    if status != 200:
        raise WuError(f"HTTP {status}")
    if body == "success":
        return
    raise WuError(f"unexpected reply: {body[:100]}")
