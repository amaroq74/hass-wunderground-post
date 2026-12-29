"""Weather Underground Post integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_STATION_ID
from .poster import Poster

type WundergroundPostConfigEntry = ConfigEntry[Poster]

PLATFORMS = [Platform.SENSOR, Platform.SWITCH, Platform.BUTTON]


async def async_setup_entry(
    hass: HomeAssistant, entry: WundergroundPostConfigEntry
) -> bool:
    """Create the poster, add the entities and start the timer."""
    poster = Poster(
        hass,
        entry.data[CONF_STATION_ID],
        entry.options,
        on_key_rejected=lambda: entry.async_start_reauth(hass),
    )
    entry.runtime_data = poster
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    poster.start()
    entry.async_on_unload(poster.stop)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: WundergroundPostConfigEntry
) -> bool:
    """Unload the entities and stop the poster."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
