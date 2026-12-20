"""The last-post sensor."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WundergroundPostConfigEntry
from .entity import WundergroundPostEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WundergroundPostConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the last-post sensor."""
    async_add_entities([LastPostSensor(entry)])


class LastPostSensor(WundergroundPostEntity, SensorEntity):
    """Time and outcome of the most recent post."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _unrecorded_attributes = frozenset({"result", "trigger", "fields"})

    def __init__(self, entry: WundergroundPostConfigEntry) -> None:
        super().__init__(entry, "last_post")

    @property
    def native_value(self) -> datetime | None:
        last = self.poster.last_result
        return last.time if last else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        last = self.poster.last_result
        if last is None:
            return None
        return {
            "result": "ok" if last.ok else last.error,
            "trigger": last.trigger,
            "fields": dict(last.fields),
        }

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.poster.add_listener(self.async_write_ha_state))
