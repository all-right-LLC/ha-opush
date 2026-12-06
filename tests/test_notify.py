"""Tests for the Opush notify entity."""

from __future__ import annotations

from unittest.mock import MagicMock

from opush import OpushError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.opush.const import DOMAIN
from homeassistant.components.notify import (
    ATTR_MESSAGE,
    ATTR_TITLE,
    DOMAIN as NOTIFY_DOMAIN,
    SERVICE_SEND_MESSAGE,
)
from homeassistant.const import ATTR_ENTITY_ID, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .conftest import setup_integration

ENTITY_ID = "notify.phone"

pytestmark = pytest.mark.usefixtures("mock_check_server")


async def test_entity(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_client: MagicMock,
    entity_registry: er.EntityRegistry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """Test the entity is named after the entry and has a stable unique ID."""
    await setup_integration(hass, mock_config_entry)
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == STATE_UNKNOWN
    entity = entity_registry.async_get(ENTITY_ID)
    assert entity is not None
    assert entity.unique_id == mock_config_entry.entry_id
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, mock_config_entry.entry_id), mock_config_entry.entry_id
    )
    assert device is not None
    assert device.name == "Phone"
    assert device.entry_type is dr.DeviceEntryType.SERVICE


@pytest.mark.parametrize(
    ("data", "expected_kwargs"),
    [
        ({ATTR_MESSAGE: "Door open", ATTR_TITLE: "Garage"}, {"title": "Garage"}),
        ({ATTR_MESSAGE: "Door open"}, {}),
    ],
)
async def test_send_message(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_client: MagicMock,
    data: dict[str, str],
    expected_kwargs: dict[str, str],
) -> None:
    """Test notify.send_message sends a push."""
    await setup_integration(hass, mock_config_entry)
    await hass.services.async_call(
        NOTIFY_DOMAIN,
        SERVICE_SEND_MESSAGE,
        {ATTR_ENTITY_ID: ENTITY_ID, **data},
        blocking=True,
    )
    client = mock_client.clients[0]
    client.push.assert_awaited_once_with("Door open", **expected_kwargs)
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state != STATE_UNKNOWN


async def test_send_message_error(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    """Test an SDK error becomes a Home Assistant error."""
    await setup_integration(hass, mock_config_entry)
    mock_client.clients[0].push.side_effect = OpushError("device not found", status=404)
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            NOTIFY_DOMAIN,
            SERVICE_SEND_MESSAGE,
            {ATTR_ENTITY_ID: ENTITY_ID, ATTR_MESSAGE: "hi"},
            blocking=True,
        )
    assert err.value.translation_key == "send_failed"
    assert err.value.translation_placeholders == {"error": "404: device not found"}
