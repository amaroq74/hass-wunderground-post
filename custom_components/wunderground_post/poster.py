"""The poster: decides when to upload and records the result."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HassJob,
    HomeAssistant,
    callback,
)
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.util import dt as dt_util

from .const import (
    CONF_INTERVAL,
    CONF_MIN_GAP,
    CONF_STATION_KEY,
    CONF_TRIGGER,
    FIELDS,
    SETTLE_DELAY,
)
from .weather import read_weather
from .wu import WuAuthError, WuError, build_params, format_fields, upload

_LOGGER = logging.getLogger(__name__)

TRIGGER_INTERVAL = "interval"
TRIGGER_SENSOR = "sensor"
TRIGGER_BUTTON = "button"


@dataclass(frozen=True)
class PostResult:
    """The outcome of one post."""

    time: datetime
    trigger: str
    ok: bool
    error: str | None
    fields: dict[str, str] = field(default_factory=dict)


class Poster:
    """Uploads weather data to WU for one config entry."""

    def __init__(
        self,
        hass: HomeAssistant,
        station_id: str,
        options: Mapping[str, Any],
        on_key_rejected: Callable[[], None] | None = None,
    ) -> None:
        self.hass = hass
        self.station_id = station_id
        self.enabled = True
        self.key_rejected = False
        self._on_key_rejected = on_key_rejected
        self.last_result: PostResult | None = None
        self._key: str = options[CONF_STATION_KEY]
        self._interval = timedelta(seconds=options[CONF_INTERVAL])
        self._gap = float(options[CONF_MIN_GAP])
        self._sensors = {name: options.get(f"sensor_{name}") or "" for name in FIELDS}
        self._trigger_entity = (
            options.get(CONF_TRIGGER) or self._sensors["wind_direction"] or None
        )
        self._warned: set[str] = set()
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._unsub_pending: CALLBACK_TYPE | None = None
        self._unsub_settle: CALLBACK_TYPE | None = None
        self._task: asyncio.Task | None = None
        self._last_start: float | None = None
        self._pending: str | None = None
        self._failing = False
        self._fire_job = HassJob(self._fire_pending, cancel_on_shutdown=True)
        self._settle_job = HassJob(self._settled, cancel_on_shutdown=True)

    def start(self) -> None:
        """Start the interval timer and the trigger-sensor listener."""
        self._unsubs.append(
            async_track_time_interval(
                self.hass,
                self._on_interval,
                self._interval,
                cancel_on_shutdown=True,
            )
        )
        if self._trigger_entity:
            self._unsubs.append(
                async_track_state_change_event(
                    self.hass, self._trigger_entity, self._on_trigger
                )
            )

    @callback
    def stop(self) -> None:
        """Cancel the timer, the listener, any pending and any running post."""
        self._stop_requests()
        if self._task and not self._task.done():
            self._task.cancel()

    @callback
    def _stop_requests(self) -> None:
        """Cancel the timer, the listener and any pending post."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._unsub_pending:
            self._unsub_pending()
            self._unsub_pending = None
        if self._unsub_settle:
            self._unsub_settle()
            self._unsub_settle = None
        self._pending = None

    @callback
    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call listener after each post; return a function that removes it."""
        self._listeners.append(listener)

        @callback
        def remove() -> None:
            self._listeners.remove(listener)

        return remove

    @callback
    def _on_interval(self, _now: datetime) -> None:
        if self.enabled:
            self.request(TRIGGER_INTERVAL)

    @callback
    def _on_trigger(self, event: Event[EventStateChangedData]) -> None:
        old = event.data["old_state"]
        new = event.data["new_state"]
        if old is None or new is None or old.state == new.state:
            return
        if new.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return
        if self.enabled and self._unsub_settle is None:
            # Changes inside the settle delay become one request.
            self._unsub_settle = async_call_later(
                self.hass, SETTLE_DELAY, self._settle_job
            )

    @callback
    def _settled(self, _now: datetime) -> None:
        self._unsub_settle = None
        if self.enabled:
            self.request(TRIGGER_SENSOR)

    @callback
    def request(self, trigger: str) -> None:
        """Ask for a post; it goes out as soon as the minimum gap allows."""
        if self.key_rejected:
            return
        self._pending = trigger
        self._schedule()

    @callback
    def _schedule(self) -> None:
        if self._pending is None or self._unsub_pending:
            return
        if self._task and not self._task.done():
            return  # the running post reschedules when it ends
        wait = 0.0
        if self._last_start is not None:
            now = dt_util.utcnow().timestamp()
            # If the clock stepped backwards, count the last post as just now,
            # so posts wait one gap, not as long as the step.
            self._last_start = min(self._last_start, now)
            wait = self._last_start + self._gap - now
        if wait > 0:
            self._unsub_pending = async_call_later(self.hass, wait, self._fire_job)
            return
        trigger, self._pending = self._pending, None
        self._last_start = dt_util.utcnow().timestamp()
        self._task = self.hass.async_create_background_task(
            self._post(trigger), f"wunderground_post {self.station_id}"
        )

    @callback
    def _fire_pending(self, _now: datetime) -> None:
        self._unsub_pending = None
        self._schedule()

    async def _post(self, trigger: str) -> None:
        try:
            fields = format_fields(read_weather(self.hass, self._sensors, self._warned))
            if not fields:
                self._record(trigger, "no weather data", fields)
                return
            params = build_params(
                self.station_id,
                self._key,
                fields,
                round(self._gap),
                dt_util.utcnow(),
            )
            try:
                await upload(async_get_clientsession(self.hass), params)
            except WuAuthError as err:
                # The same key would only be rejected again, so nothing more is
                # sent until a new key reloads the entry.
                self.key_rejected = True
                self._stop_requests()
                self._record(trigger, str(err), fields)
                if self._on_key_rejected:
                    self._on_key_rejected()
            except WuError as err:
                self._record(trigger, str(err), fields)
            except Exception as err:  # noqa: BLE001 - keep posting after a bug
                # The exception text is not logged: it could hold the URL and key.
                self._record(trigger, f"internal error: {type(err).__name__}", fields)
            else:
                self._record(trigger, None, fields)
        finally:
            self._task = None
            self._schedule()

    def _record(self, trigger: str, error: str | None, fields: dict[str, str]) -> None:
        self.last_result = PostResult(
            time=dt_util.utcnow(),
            trigger=trigger,
            ok=error is None,
            error=error,
            fields=fields,
        )
        if error is None:
            if self._failing:
                _LOGGER.info(
                    "Weather Underground posts for %s work again", self.station_id
                )
            self._failing = False
        else:
            level = logging.DEBUG if self._failing else logging.WARNING
            _LOGGER.log(
                level,
                "Weather Underground post for %s failed: %s",
                self.station_id,
                error,
            )
            self._failing = True
        for listener in list(self._listeners):
            listener()
