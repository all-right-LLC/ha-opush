"""Tests for the Opush helpers (key parsing and the health check)."""

from __future__ import annotations

import httpx
import pytest
import respx

from custom_components.opush.helpers import (
    InvalidTargetError,
    async_check_server,
    parse_target,
    target_from_data,
)
from homeassistant.core import HomeAssistant

from .conftest import KEY


async def test_parse_target(hass: HomeAssistant) -> None:
    """Test parsing keys and URLs."""
    target = parse_target(hass, f"https://opu.sh/c/{KEY}")
    assert target.channel
    assert target.push_url == f"https://opu.sh/c/{KEY}"
    assert target_from_data(target.as_data()) == target
    with pytest.raises(InvalidTargetError):
        parse_target(hass, "x" * 21)


async def test_target_from_old_data() -> None:
    """Test defaults for data without server or channel."""
    target = target_from_data({"key": KEY})
    assert target.server == "https://opu.sh"
    assert not target.channel


@respx.mock
@pytest.mark.parametrize(
    ("route", "expected"),
    [
        (httpx.Response(200, text="ok"), True),
        (httpx.Response(503), False),
        (httpx.ConnectError("down"), False),
    ],
)
async def test_check_server(
    hass: HomeAssistant, route: httpx.Response | Exception, expected: bool
) -> None:
    """Test the health check only reads /healthz."""
    mock = respx.get("https://push.example.com/api/healthz")
    if isinstance(route, Exception):
        mock.side_effect = route
    else:
        mock.return_value = route
    assert await async_check_server(hass, "https://push.example.com/api") is expected
    assert mock.called
