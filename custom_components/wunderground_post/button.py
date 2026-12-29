"""The post-now button."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WundergroundPostConfigEntry
from .const import DOMAIN
from .entity import WundergroundPostEntity
from .poster import TRIGGER_BUTTON


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WundergroundPostConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the post-now button."""
    async_add_entities([PostNowButton(entry)])


class PostNowButton(WundergroundPostEntity, ButtonEntity):
    """Asks for one post, subject to the minimum gap, even while paused."""

    def __init__(self, entry: WundergroundPostConfigEntry) -> None:
        super().__init__(entry, "post_now")

    async def async_press(self) -> None:
        if self.poster.key_rejected:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="key_rejected"
            )
        self.poster.request(TRIGGER_BUTTON)
