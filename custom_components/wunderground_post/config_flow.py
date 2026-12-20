"""Config flow for Weather Underground Post."""

from __future__ import annotations

from homeassistant.config_entries import ConfigFlow

from .const import DOMAIN


class WundergroundPostConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a Weather Underground station."""

    VERSION = 1
