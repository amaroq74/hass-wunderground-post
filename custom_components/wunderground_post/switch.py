"""The uploads switch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import WundergroundPostConfigEntry
from .entity import WundergroundPostEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WundergroundPostConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the uploads switch."""
    async_add_entities([UploadsSwitch(entry)])


class UploadsSwitch(WundergroundPostEntity, SwitchEntity, RestoreEntity):
    """Pauses the interval and trigger-sensor posts."""

    def __init__(self, entry: WundergroundPostConfigEntry) -> None:
        super().__init__(entry, "uploads")

    @property
    def is_on(self) -> bool:
        return self.poster.enabled

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        self.poster.enabled = last is None or last.state != STATE_OFF

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.poster.enabled = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.poster.enabled = False
        self.async_write_ha_state()
