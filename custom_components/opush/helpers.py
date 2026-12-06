"""Helpers shared by the Opush config flow and setup."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import logging
import re
from typing import Any

import httpx

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.httpx_client import get_async_client
from opush import AsyncOpush

from .const import (
    CONF_CHANNEL,
    CONF_KEY,
    CONF_SERVER,
    DEFAULT_SERVER,
    HEALTH_TIMEOUT,
    KEY_PATTERN,
)

_LOGGER = logging.getLogger(__name__)

_KEY_RE = re.compile(KEY_PATTERN)

type OpushConfigEntry = ConfigEntry[AsyncOpush]


class InvalidTargetError(ValueError):
    """The push key, push URL, or server URL can't be used."""


@dataclass(frozen=True)
class OpushTarget:
    """Where pushes go: a device key or a team channel on a server."""

    key: str
    server: str
    channel: bool

    @property
    def push_url(self) -> str:
        """Return the push URL of this target."""
        return (
            f"{self.server}/c/{self.key}"
            if self.channel
            else f"{self.server}/{self.key}"
        )

    @property
    def unique_id(self) -> str:
        """Return an ID that is the same for the same target."""
        return self.push_url

    def as_data(self) -> dict[str, Any]:
        """Return the config entry data."""
        return {
            CONF_KEY: self.key,
            CONF_SERVER: self.server,
            CONF_CHANNEL: self.channel,
        }


def parse_target(
    hass: HomeAssistant, key_or_url: str, server: str | None = None
) -> OpushTarget:
    """Parse a push key or push URL, plus an optional server URL.

    A server given explicitly wins over the server found in a push URL, which
    wins over the hosted service.
    """
    value = key_or_url.strip()
    server = (server or "").strip() or None
    try:
        # The SDK parses keys and URLs (including team channels and enterprise
        # path prefixes). The client only stores the shared httpx client and is
        # thrown away right after; nothing is sent.
        client = AsyncOpush(value, server=server, http_client=get_async_client(hass))
    except ValueError as err:
        raise InvalidTargetError(str(err)) from err
    key = client.channel or (client.keys[0] if client.keys else "")
    if not _KEY_RE.match(key):
        raise InvalidTargetError("invalid key format")
    resolved = client.server
    if not resolved.startswith(("http://", "https://")):
        raise InvalidTargetError("invalid server")  # pragma: no cover - SDK checks this
    return OpushTarget(key=key, server=resolved, channel=client.channel is not None)


def target_from_data(data: Mapping[str, Any]) -> OpushTarget:
    """Return the target stored in a config entry."""
    return OpushTarget(
        key=data[CONF_KEY],
        server=data.get(CONF_SERVER, DEFAULT_SERVER),
        channel=bool(data.get(CONF_CHANNEL, False)),
    )


def create_client(hass: HomeAssistant, target: OpushTarget) -> AsyncOpush:
    """Create an SDK client that uses Home Assistant's shared httpx client."""
    http_client = get_async_client(hass)
    if target.channel:
        return AsyncOpush(
            channel=target.key, server=target.server, http_client=http_client
        )
    return AsyncOpush(target.key, server=target.server, http_client=http_client)


async def async_check_server(hass: HomeAssistant, server: str) -> bool:
    """Return True if the server answers its health check.

    This sends nothing to any device.
    """
    try:
        response = await get_async_client(hass).get(
            f"{server}/healthz", timeout=HEALTH_TIMEOUT, follow_redirects=True
        )
    except httpx.HTTPError as err:
        _LOGGER.debug("Health check of %s failed: %r", server, err)
        return False
    if response.status_code != 200:
        _LOGGER.debug(
            "Health check of %s returned HTTP %s", server, response.status_code
        )
    return response.status_code == 200
