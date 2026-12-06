"""Tests for Opush diagnostics."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from homeassistant.core import HomeAssistant

from .conftest import KEY, setup_integration


@pytest.mark.usefixtures("mock_check_server")
async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_config_entry: MockConfigEntry,
    mock_client: MagicMock,
) -> None:
    """Test the key is redacted."""
    await setup_integration(hass, mock_config_entry)
    result = await get_diagnostics_for_config_entry(
        hass, hass_client, mock_config_entry
    )
    assert KEY not in str(result)
    assert result == {
        "entry": {
            "title": "Phone",
            "version": 1,
            "data": {
                "key": "**REDACTED**",
                "server": "https://opu.sh",
                "channel": False,
            },
        }
    }
