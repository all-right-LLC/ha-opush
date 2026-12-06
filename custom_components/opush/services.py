"""Actions of the Opush integration."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import probatio

from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, service
from opush import AsyncOpush, AsyncQuestion, Button, OpushError, QuestionState

from .const import DOMAIN
from .helpers import OpushConfigEntry

_LOGGER = logging.getLogger(__name__)

SERVICE_SEND = "send"
SERVICE_RECALL = "recall"
SERVICE_ASK = "ask"

ATTR_MESSAGE = "message"
ATTR_TITLE = "title"
ATTR_SUBTITLE = "subtitle"
ATTR_LEVEL = "level"
ATTR_GROUP = "group"
ATTR_URL = "url"
ATTR_IMAGE = "image"
ATTR_SOUND = "sound"
ATTR_ID = "id"
ATTR_BUTTONS = "buttons"
ATTR_CALL = "call"
ATTR_ESCALATE = "escalate"
ATTR_OPTIONS = "options"
ATTR_ALLOW_TEXT = "allow_text"
ATTR_TIMEOUT = "timeout"
ATTR_METHOD = "method"

# Selector values must be snake_case; the API uses camelCase.
LEVELS = {
    "passive": "passive",
    "active": "active",
    "time_sensitive": "timeSensitive",
    "timeSensitive": "timeSensitive",
}
METHODS = ("GET", "POST")
MAX_BUTTONS = 2
MAX_OPTIONS = 4
ASK_TIMEOUT_DEFAULT = 300
ASK_TIMEOUT_MIN = 60
ASK_TIMEOUT_MAX = 3600

BUTTON_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_TITLE): cv.string,
        probatio.Required(ATTR_URL): cv.string,
        probatio.Optional(ATTR_METHOD): probatio.All(
            probatio.Upper, probatio.In(METHODS)
        ),
    }
)

SEND_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Required(ATTR_MESSAGE): cv.string,
        probatio.Optional(ATTR_TITLE): cv.string,
        probatio.Optional(ATTR_SUBTITLE): cv.string,
        probatio.Optional(ATTR_LEVEL): probatio.All(
            probatio.In(LEVELS), LEVELS.__getitem__
        ),
        probatio.Optional(ATTR_GROUP): cv.string,
        probatio.Optional(ATTR_URL): cv.string,
        probatio.Optional(ATTR_IMAGE): cv.string,
        probatio.Optional(ATTR_SOUND): cv.string,
        probatio.Optional(ATTR_ID): cv.string,
        probatio.Optional(ATTR_BUTTONS): probatio.All(
            cv.ensure_list, probatio.Length(max=MAX_BUTTONS), [BUTTON_SCHEMA]
        ),
        probatio.Optional(ATTR_CALL): cv.boolean,
        probatio.Optional(ATTR_ESCALATE): cv.boolean,
    }
)

RECALL_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Required(ATTR_ID): cv.string,
    }
)

ASK_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Required(ATTR_TITLE): cv.string,
        probatio.Optional(ATTR_MESSAGE): cv.string,
        probatio.Optional(ATTR_OPTIONS): probatio.All(
            cv.ensure_list, probatio.Length(max=MAX_OPTIONS), [cv.string]
        ),
        probatio.Optional(ATTR_ALLOW_TEXT, default=False): cv.boolean,
        probatio.Optional(ATTR_TIMEOUT, default=ASK_TIMEOUT_DEFAULT): probatio.All(
            probatio.Coerce(int),
            probatio.Range(min=ASK_TIMEOUT_MIN, max=ASK_TIMEOUT_MAX),
        ),
    }
)

# Service fields that map one to one to push options of the SDK.
_PASSTHROUGH = (
    ATTR_TITLE,
    ATTR_SUBTITLE,
    ATTR_LEVEL,
    ATTR_GROUP,
    ATTR_URL,
    ATTR_IMAGE,
    ATTR_SOUND,
    ATTR_ID,
)


def _get_client(hass: HomeAssistant, call: ServiceCall) -> AsyncOpush:
    """Return the client of the config entry the action targets."""
    entry: OpushConfigEntry = service.async_get_config_entry(
        hass, DOMAIN, call.data[ATTR_CONFIG_ENTRY_ID]
    )
    return entry.runtime_data


def _request_failed(err: OpushError) -> HomeAssistantError:
    """Turn an SDK error into a translated Home Assistant error."""
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key="send_failed",
        translation_placeholders={"error": str(err)},
    )


def _invalid_request(err: ValueError) -> ServiceValidationError:
    """Turn an SDK validation error into a translated validation error."""
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="invalid_request",
        translation_placeholders={"error": str(err)},
    )


def push_options(data: dict[str, Any]) -> dict[str, Any]:
    """Return the SDK push options for the data of an ``opush.send`` call."""
    options: dict[str, Any] = {
        name: data[name] for name in _PASSTHROUGH if data.get(name) not in (None, "")
    }
    if buttons := data.get(ATTR_BUTTONS):
        options["buttons"] = [
            Button(button[ATTR_TITLE], button[ATTR_URL], method=button.get(ATTR_METHOD))
            for button in buttons
        ]
    if data.get(ATTR_CALL):
        options["call"] = True
    if data.get(ATTR_ESCALATE):
        options["escalate"] = True
    return options


def _answer(state: QuestionState, status: str | None = None) -> dict[str, Any]:
    """Return the response of ``opush.ask``."""
    answer = state.answer
    return {
        "status": status or state.status,
        "option": answer.option if answer else None,
        "option_index": answer.option_index if answer else None,
        "text": answer.text if answer else None,
    }


async def _async_send(call: ServiceCall) -> ServiceResponse:
    """Send a push with every option."""
    client = _get_client(call.hass, call)
    try:
        result = await client.push(
            call.data[ATTR_MESSAGE], **push_options(dict(call.data))
        )
    except ValueError as err:
        raise _invalid_request(err) from err
    except OpushError as err:
        raise _request_failed(err) from err
    if not call.return_response:
        return None
    return dict(result.raw)


async def _async_recall(call: ServiceCall) -> None:
    """Remove a push sent with an ``id`` from the devices."""
    client = _get_client(call.hass, call)
    try:
        await client.recall(call.data[ATTR_ID])
    except ValueError as err:
        raise _invalid_request(err) from err
    except OpushError as err:
        raise _request_failed(err) from err


async def _async_ask(call: ServiceCall) -> ServiceResponse:
    """Ask a question on the device and wait for the answer."""
    client = _get_client(call.hass, call)
    if client.channel is not None:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="ask_needs_device"
        )
    options: list[str] = call.data.get(ATTR_OPTIONS) or []
    allow_text: bool = call.data[ATTR_ALLOW_TEXT]
    if not options and not allow_text:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="ask_needs_answer"
        )
    timeout: int = call.data[ATTR_TIMEOUT]
    try:
        question = await client.ask(
            call.data[ATTR_TITLE],
            body=call.data.get(ATTR_MESSAGE) or None,
            options=options or None,
            allow_text=allow_text,
            timeout=timeout,
        )
    except ValueError as err:
        raise _invalid_request(err) from err
    except OpushError as err:
        raise _request_failed(err) from err

    try:
        state = await question.wait(timeout=timeout)
    except asyncio.CancelledError:
        # The automation was stopped: take the question off the device.
        await _async_cancel_quietly(question)
        raise
    except OpushError as err:
        await _async_cancel_quietly(question)
        raise _request_failed(err) from err

    if state.pending:
        # Nobody answered in time. Remove the notification and report it.
        await _async_cancel_quietly(question)
        return _answer(state, "expired")
    return _answer(state)


async def _async_cancel_quietly(question: AsyncQuestion) -> None:
    """Cancel a question, ignoring errors."""
    try:
        await asyncio.shield(question.cancel())
    except OpushError, asyncio.CancelledError:
        _LOGGER.debug("Could not cancel question %s", question.id)


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the Opush actions."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND,
        _async_send,
        schema=SEND_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_RECALL, _async_recall, schema=RECALL_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_ASK,
        _async_ask,
        schema=ASK_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
