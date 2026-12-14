"""Tests for the Opush config flow."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.opush.const import CONF_CHANNEL, CONF_KEY, CONF_SERVER, DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import KEY, SERVER

pytestmark = pytest.mark.usefixtures("mock_check_server")


@pytest.mark.parametrize(
    ("user_input", "title", "data", "unique_id"),
    [
        (
            {CONF_KEY: KEY, CONF_NAME: "Phone"},
            "Phone",
            {CONF_KEY: KEY, CONF_SERVER: SERVER, CONF_CHANNEL: False},
            f"{SERVER}/{KEY}",
        ),
        (
            {CONF_KEY: f"  https://opu.sh/{KEY}/Title/Body?sound=chime  "},
            "Opush",
            {CONF_KEY: KEY, CONF_SERVER: SERVER, CONF_CHANNEL: False},
            f"{SERVER}/{KEY}",
        ),
        (
            {CONF_KEY: f"https://opu.sh/c/{KEY}", CONF_NAME: " "},
            "Opush",
            {CONF_KEY: KEY, CONF_SERVER: SERVER, CONF_CHANNEL: True},
            f"{SERVER}/c/{KEY}",
        ),
        (
            {CONF_KEY: f"https://push.example.com/api/{KEY}", CONF_NAME: "Work"},
            "Work",
            {
                CONF_KEY: KEY,
                CONF_SERVER: "https://push.example.com/api",
                CONF_CHANNEL: False,
            },
            f"https://push.example.com/api/{KEY}",
        ),
        (
            {CONF_KEY: KEY, CONF_SERVER: "https://push.example.com/api/"},
            "Opush",
            {
                CONF_KEY: KEY,
                CONF_SERVER: "https://push.example.com/api",
                CONF_CHANNEL: False,
            },
            f"https://push.example.com/api/{KEY}",
        ),
    ],
)
async def test_user_flow(
    hass: HomeAssistant,
    mock_check_server: AsyncMock,
    user_input: dict[str, str],
    title: str,
    data: dict[str, object],
    unique_id: str,
) -> None:
    """Test a successful user flow for keys, URLs, channels and servers."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}

    with patch("custom_components.opush.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == title
    assert result["data"] == data
    assert result["result"].unique_id == unique_id
    mock_check_server.assert_awaited_with(hass, data[CONF_SERVER])


@pytest.mark.parametrize(
    ("user_input", "errors"),
    [
        ({CONF_KEY: "too-short"}, {CONF_KEY: "invalid_key"}),
        ({CONF_KEY: "a/b"}, {CONF_KEY: "invalid_key"}),
        ({CONF_KEY: "   "}, {CONF_KEY: "invalid_key"}),
        ({CONF_KEY: "https://opu.sh/"}, {CONF_KEY: "invalid_key"}),
        ({CONF_KEY: KEY, CONF_SERVER: "opu.sh"}, {CONF_SERVER: "invalid_server"}),
    ],
)
async def test_user_flow_invalid_input(
    hass: HomeAssistant,
    mock_check_server: AsyncMock,
    user_input: dict[str, str],
    errors: dict[str, str],
) -> None:
    """Test invalid keys and servers, then recovering."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors
    mock_check_server.assert_not_awaited()

    with patch("custom_components.opush.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_KEY: KEY}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize(
    ("side_effect", "error"),
    [(False, "cannot_connect"), (RuntimeError("boom"), "unknown")],
)
async def test_user_flow_server_errors(
    hass: HomeAssistant,
    mock_check_server: AsyncMock,
    side_effect: object,
    error: str,
) -> None:
    """Test the health check failing, then recovering."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    if isinstance(side_effect, Exception):
        mock_check_server.side_effect = side_effect
    else:
        mock_check_server.return_value = side_effect
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_KEY: KEY}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    mock_check_server.side_effect = None
    mock_check_server.return_value = True
    with patch("custom_components.opush.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_KEY: KEY}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_already_configured(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test the same target can't be added twice."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_KEY: f"https://opu.sh/{KEY}"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_channel_and_device_are_different(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test a team channel with the same key is a different target."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    with patch("custom_components.opush.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_KEY: f"https://opu.sh/c/{KEY}"}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_reconfigure(
    hass: HomeAssistant, mock_channel_entry: MockConfigEntry
) -> None:
    """Test changing the server and name of an entry."""
    mock_channel_entry.add_to_hass(hass)
    result = await mock_channel_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    # The form is prefilled with the channel URL so the entry stays a channel.
    schema_keys = {str(k): k for k in result["data_schema"].schema}
    assert schema_keys[CONF_KEY].default() == f"{SERVER}/c/{KEY}"

    with patch("custom_components.opush.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_KEY: f"{SERVER}/c/{KEY}",
                CONF_SERVER: "https://push.example.com",
                CONF_NAME: "Ops",
            },
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_channel_entry.title == "Ops"
    assert mock_channel_entry.unique_id == f"https://push.example.com/c/{KEY}"
    assert mock_channel_entry.data == {
        CONF_KEY: KEY,
        CONF_SERVER: "https://push.example.com",
        CONF_CHANNEL: True,
    }


async def test_reconfigure_same_target(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test renaming without changing the target."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reconfigure_flow(hass)
    with patch("custom_components.opush.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_KEY: KEY, CONF_NAME: "Renamed"}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.title == "Renamed"
    assert mock_config_entry.unique_id == f"{SERVER}/{KEY}"


async def test_reconfigure_errors_and_duplicate(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_channel_entry: MockConfigEntry,
) -> None:
    """Test reconfigure shows errors and refuses another entry's target."""
    mock_config_entry.add_to_hass(hass)
    mock_channel_entry.add_to_hass(hass)
    result = await mock_channel_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_KEY: "nope"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_KEY: "invalid_key"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_KEY: KEY}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_key_field_is_hidden(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test the push key uses a password field in the user and reconfigure steps."""
    from homeassistant.helpers.selector import TextSelectorType

    def key_type(result) -> str:
        for marker, selector in result["data_schema"].schema.items():
            if str(marker) == CONF_KEY:
                return selector.config["type"]
        raise AssertionError("key field missing")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert key_type(result) == TextSelectorType.PASSWORD

    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reconfigure_flow(hass)
    assert key_type(result) == TextSelectorType.PASSWORD
