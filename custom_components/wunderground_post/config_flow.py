"""Setup and options forms."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import probatio
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    DurationSelector,
    DurationSelectorConfig,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util import dt as dt_util

from .const import (
    CONF_INTERVAL,
    CONF_MIN_GAP,
    CONF_STATION_ID,
    CONF_STATION_KEY,
    CONF_TRIGGER,
    DEFAULT_INTERVAL,
    DEFAULT_MIN_GAP,
    DOMAIN,
    FIELDS,
    MAX_INTERVAL,
    MAX_MIN_GAP,
    MIN_INTERVAL,
    MIN_MIN_GAP,
)
from .wu import WuAuthError, WuError, build_params, normalize_station_id, upload

PICKERS = (CONF_TRIGGER, *(f"sensor_{field}" for field in FIELDS))

DEFAULTS: dict[str, Any] = {
    CONF_INTERVAL: DEFAULT_INTERVAL,
    CONF_MIN_GAP: DEFAULT_MIN_GAP,
}


async def validate_credentials(
    hass: HomeAssistant, station_id: str, key: str
) -> str | None:
    """Upload once with no weather values; return an error key or None."""
    params = build_params(station_id, key, {}, DEFAULT_MIN_GAP, dt_util.utcnow())
    try:
        await upload(async_get_clientsession(hass), params)
    except WuAuthError:
        return "invalid_auth"
    except WuError:
        return "cannot_connect"
    return None


def _suggest(key: str, value: Any) -> probatio.Optional:
    """Return an optional key that pre-fills a value the user can clear."""
    if value in (None, ""):
        return probatio.Optional(key)
    return probatio.Optional(key, description={"suggested_value": value})


def _password() -> TextSelector:
    return TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _to_duration(seconds: int) -> dict[str, int]:
    """Show whole seconds as a duration selector value."""
    return {
        "hours": seconds // 3600,
        "minutes": seconds % 3600 // 60,
        "seconds": seconds % 60,
    }


def _to_seconds(value: dict[str, Any]) -> int:
    """Convert a duration selector value to whole seconds."""
    return int(
        value.get("days", 0) * 86400
        + value.get("hours", 0) * 3600
        + value.get("minutes", 0) * 60
        + value.get("seconds", 0)
    )


def settings_schema(values: dict[str, Any], *, with_key: bool) -> probatio.Schema:
    """Return the key (options only), timing and sensor form."""
    schema: dict[Any, Any] = {}
    if with_key:
        schema[
            probatio.Required(
                CONF_STATION_KEY,
                description={"suggested_value": values.get(CONF_STATION_KEY)},
            )
        ] = _password()
    schema[
        probatio.Required(CONF_INTERVAL, default=_to_duration(values[CONF_INTERVAL]))
    ] = DurationSelector(DurationSelectorConfig(enable_day=False))
    schema[probatio.Required(CONF_MIN_GAP, default=values[CONF_MIN_GAP])] = (
        NumberSelector(
            NumberSelectorConfig(
                min=MIN_MIN_GAP,
                max=MAX_MIN_GAP,
                step=1,
                unit_of_measurement="s",
                mode=NumberSelectorMode.BOX,
            )
        )
    )
    for key in PICKERS:
        schema[_suggest(key, values.get(key))] = EntitySelector(
            EntitySelectorConfig(domain="sensor")
        )
    return probatio.Schema(schema)


def parse_settings(
    user_input: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, str]]:
    """Return the settings to store and any field errors."""
    errors: dict[str, str] = {}
    interval = _to_seconds(user_input[CONF_INTERVAL])
    if not MIN_INTERVAL <= interval <= MAX_INTERVAL:
        errors[CONF_INTERVAL] = "invalid_interval"
    settings: dict[str, Any] = {
        CONF_INTERVAL: interval,
        CONF_MIN_GAP: int(user_input[CONF_MIN_GAP]),
    }
    for key in PICKERS:
        settings[key] = user_input.get(key) or ""
    return settings, errors


def _shown(user_input: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    """Values to re-show after an error: what was typed, interval in seconds."""
    return user_input | {CONF_INTERVAL: settings[CONF_INTERVAL]}


class WundergroundPostConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a Weather Underground station."""

    VERSION = 1

    def __init__(self) -> None:
        """Start with no collected values."""
        self._station_id = ""
        self._key = ""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the station ID and key, and check them."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                station_id = normalize_station_id(user_input[CONF_STATION_ID])
            except ValueError:
                errors[CONF_STATION_ID] = "invalid_station_id"
            else:
                await self.async_set_unique_id(station_id)
                self._abort_if_unique_id_configured()
                key = user_input[CONF_STATION_KEY]
                if error := await validate_credentials(self.hass, station_id, key):
                    errors["base"] = error
                else:
                    self._station_id = station_id
                    self._key = key
                    return await self.async_step_settings()
        values = user_input or {}
        schema = probatio.Schema(
            {
                probatio.Required(
                    CONF_STATION_ID, default=values.get(CONF_STATION_ID, "")
                ): TextSelector(),
                probatio.Required(CONF_STATION_KEY): _password(),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the timing and the weather sensors."""
        errors: dict[str, str] = {}
        values = dict(DEFAULTS)
        if user_input is not None:
            settings, errors = parse_settings(user_input)
            if not errors:
                return self.async_create_entry(
                    title=f"Weather Underground {self._station_id}",
                    data={CONF_STATION_ID: self._station_id},
                    options={CONF_STATION_KEY: self._key, **settings},
                )
            values = _shown(user_input, settings)
        return self.async_show_form(
            step_id="settings",
            data_schema=settings_schema(values, with_key=False),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start when Weather Underground rejects the stored key."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new key, check it, and reload the entry with it."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        station_id = entry.data[CONF_STATION_ID]
        if user_input is not None:
            key = user_input[CONF_STATION_KEY]
            if error := await validate_credentials(self.hass, station_id, key):
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    entry, options={**entry.options, CONF_STATION_KEY: key}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=probatio.Schema(
                {probatio.Required(CONF_STATION_KEY): _password()}
            ),
            description_placeholders={"station_id": station_id},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> WundergroundPostOptionsFlow:
        """Return the options form."""
        return WundergroundPostOptionsFlow()


class WundergroundPostOptionsFlow(OptionsFlowWithReload):
    """Change a station's key, timing and sensors."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and save the settings; check the key only when it changed."""
        errors: dict[str, str] = {}
        values = DEFAULTS | dict(self.config_entry.options)
        if user_input is not None:
            settings, errors = parse_settings(user_input)
            key = user_input[CONF_STATION_KEY]
            if not errors and key != self.config_entry.options.get(CONF_STATION_KEY):
                station_id = self.config_entry.data[CONF_STATION_ID]
                if error := await validate_credentials(self.hass, station_id, key):
                    errors["base"] = error
            if not errors:
                return self.async_create_entry(data={CONF_STATION_KEY: key, **settings})
            values = _shown(user_input, settings)
        return self.async_show_form(
            step_id="init",
            data_schema=settings_schema(values, with_key=True),
            errors=errors,
        )
