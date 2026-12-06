"""Notify entity for Opush."""

from __future__ import annotations

from homeassistant.components.notify import NotifyEntity, NotifyEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from opush import OpushError

from .const import DOMAIN
from .helpers import OpushConfigEntry

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpushConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Opush notify entity."""
    async_add_entities([OpushNotifyEntity(entry)])


class OpushNotifyEntity(NotifyEntity):
    """Send a message through Opush."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_features = NotifyEntityFeature.TITLE

    def __init__(self, entry: OpushConfigEntry) -> None:
        """Initialize the entity."""
        self._client = entry.runtime_data
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="All Right LLC",
            model="Opush",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://opu.sh",
        )

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        """Send a push."""
        try:
            if title:
                await self._client.push(message, title=title)
            else:
                await self._client.push(message)
        except OpushError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="send_failed",
                translation_placeholders={"error": str(err)},
            ) from err
