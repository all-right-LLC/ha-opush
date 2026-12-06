"""Diagnostics for the Opush integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_KEY
from .helpers import OpushConfigEntry

TO_REDACT = {CONF_KEY}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: OpushConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry. The push key is redacted."""
    return {
        "entry": {
            "title": entry.title,
            "version": entry.version,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
        },
    }
