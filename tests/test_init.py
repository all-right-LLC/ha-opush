"""Tests for setting up and unloading Opush."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .conftest import KEY, SERVER, setup_integration


@pytest.mark.usefixtures("mock_check_server")
async def test_setup_and_unload(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    """Test the entry sets up with the stored key and unloads."""
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED
    mock_client.assert_called_once()
    args, kwargs = mock_client.call_args
    assert args == (KEY,)
    assert kwargs["server"] == SERVER
    assert kwargs["http_client"] is not None
    assert mock_config_entry.runtime_data is mock_client.clients[0]

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.usefixtures("mock_check_server")
async def test_setup_channel(
    hass: HomeAssistant, mock_channel_entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    """Test a channel entry creates a channel client."""
    await setup_integration(hass, mock_channel_entry)
    assert mock_channel_entry.state is ConfigEntryState.LOADED
    assert mock_client.call_args.kwargs["channel"] == KEY


async def test_setup_not_ready(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_check_server: AsyncMock,
    mock_client: MagicMock,
) -> None:
    """Test setup retries when the server can't be reached."""
    mock_check_server.return_value = False
    await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    mock_client.assert_not_called()
