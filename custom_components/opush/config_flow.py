"""Config flow for the Opush integration."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import probatio

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_NAME
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import CONF_KEY, CONF_SERVER, DEFAULT_NAME, DEFAULT_SERVER, DOMAIN
from .helpers import (
    InvalidTargetError,
    OpushTarget,
    async_check_server,
    parse_target,
    target_from_data,
)

_LOGGER = logging.getLogger(__name__)

PLACEHOLDERS = {
    "example_url": f"{DEFAULT_SERVER}/YOUR_KEY",
    "default_server": DEFAULT_SERVER,
}


def _schema(defaults: Mapping[str, Any]) -> probatio.Schema:
    """Return the form schema, prefilled with ``defaults``."""
    return probatio.Schema(
        {
            probatio.Required(
                CONF_KEY, default=defaults.get(CONF_KEY, "")
            ): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
            probatio.Optional(
                CONF_SERVER,
                description={"suggested_value": defaults.get(CONF_SERVER)},
            ): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
            probatio.Optional(
                CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME)
            ): TextSelector(),
        }
    )


class OpushConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Opush."""

    VERSION = 1

    async def _async_validate(
        self, user_input: Mapping[str, Any]
    ) -> tuple[OpushTarget | None, dict[str, str]]:
        """Check the input. Never sends a push and never logs the key."""
        errors: dict[str, str] = {}
        server = (user_input.get(CONF_SERVER) or "").strip()
        if server and not server.startswith(("http://", "https://")):
            errors[CONF_SERVER] = "invalid_server"
            return None, errors
        try:
            target = parse_target(self.hass, user_input[CONF_KEY], server or None)
        except InvalidTargetError:
            errors[CONF_KEY] = "invalid_key"
            return None, errors
        try:
            reachable = await async_check_server(self.hass, target.server)
        except Exception:
            _LOGGER.exception("Unexpected error while checking the Opush server")
            errors["base"] = "unknown"
            return None, errors
        if not reachable:
            errors["base"] = "cannot_connect"
            return None, errors
        return target, errors

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the push key or push URL."""
        errors: dict[str, str] = {}
        if user_input is not None:
            target, errors = await self._async_validate(user_input)
            if target is not None:
                await self.async_set_unique_id(target.unique_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=(user_input.get(CONF_NAME) or "").strip() or DEFAULT_NAME,
                    data=target.as_data(),
                )
        return self.async_show_form(
            step_id="user",
            data_schema=_schema(user_input or {}),
            errors=errors,
            description_placeholders=PLACEHOLDERS,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the push key, server, or name of an existing entry."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            target, errors = await self._async_validate(user_input)
            if target is not None:
                if target.unique_id != entry.unique_id:
                    await self.async_set_unique_id(target.unique_id)
                    self._abort_if_unique_id_configured()
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=target.unique_id,
                    title=(user_input.get(CONF_NAME) or "").strip() or DEFAULT_NAME,
                    data=target.as_data(),
                )
        # Prefill the full push URL so a team channel stays a channel.
        current = target_from_data(entry.data)
        defaults: Mapping[str, Any] = user_input or {
            CONF_KEY: current.push_url,
            CONF_NAME: entry.title,
        }
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_schema(defaults),
            errors=errors,
            description_placeholders=PLACEHOLDERS,
        )
