"""Tests for the Opush actions."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

from opush import Button, OpushError
import probatio
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.opush.const import DOMAIN
from custom_components.opush.services import SERVICE_ASK, SERVICE_RECALL, SERVICE_SEND
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .conftest import question_state, setup_integration

pytestmark = pytest.mark.usefixtures("mock_check_server")


@pytest.fixture
async def client(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, mock_client: MagicMock
) -> MagicMock:
    """Set up the integration and return the SDK client of the entry."""
    await setup_integration(hass, mock_config_entry)
    return mock_client.clients[0]


async def test_services_registered(hass: HomeAssistant, client: MagicMock) -> None:
    """Test the actions exist."""
    for name in (SERVICE_SEND, SERVICE_RECALL, SERVICE_ASK):
        assert hass.services.has_service(DOMAIN, name)


async def test_send_all_options(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, client: MagicMock
) -> None:
    """Test opush.send maps every field and returns the response."""
    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_SEND,
        {
            ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id,
            "message": "Door open",
            "title": "Garage",
            "subtitle": "Back",
            "level": "time_sensitive",
            "group": "home",
            "url": "https://example.com",
            "image": "https://example.com/a.jpg",
            "sound": "chime",
            "id": "garage",
            "buttons": [
                {
                    "title": "Close",
                    "url": "https://example.com/close",
                    "method": "post",
                },
                {"title": "Open app", "url": "https://example.com/app"},
            ],
            "call": True,
            "escalate": True,
        },
        blocking=True,
        return_response=True,
    )
    assert response == {"code": 200, "message": "success", "timestamp": 1}
    client.push.assert_awaited_once_with(
        "Door open",
        title="Garage",
        subtitle="Back",
        level="timeSensitive",
        group="home",
        url="https://example.com",
        image="https://example.com/a.jpg",
        sound="chime",
        id="garage",
        buttons=[
            Button("Close", "https://example.com/close", method="POST"),
            Button("Open app", "https://example.com/app"),
        ],
        call=True,
        escalate=True,
    )


async def test_send_minimal_without_response(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, client: MagicMock
) -> None:
    """Test opush.send with only a message and no response."""
    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_SEND,
        {
            ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id,
            "message": "Hi",
            "title": "",
            "call": False,
            "escalate": False,
        },
        blocking=True,
    )
    assert response is None
    client.push.assert_awaited_once_with("Hi")


async def test_send_validation(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, client: MagicMock
) -> None:
    """Test the schema refuses bad levels and too many buttons."""
    with pytest.raises(probatio.Invalid):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_SEND,
            {
                ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id,
                "message": "Hi",
                "level": "critical",
            },
            blocking=True,
        )
    button = {"title": "A", "url": "https://a.example"}
    with pytest.raises(probatio.Invalid):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_SEND,
            {
                ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id,
                "message": "Hi",
                "buttons": [button, button, button],
            },
            blocking=True,
        )
    client.push.assert_not_awaited()


@pytest.mark.parametrize(
    ("service", "data", "method"),
    [
        (SERVICE_SEND, {"message": "Hi"}, "push"),
        (SERVICE_RECALL, {"id": "garage"}, "recall"),
        (SERVICE_ASK, {"title": "Q?", "options": ["Yes"]}, "ask"),
    ],
)
@pytest.mark.parametrize(
    ("error", "exception", "key"),
    [
        (OpushError("rate limited", status=429), HomeAssistantError, "send_failed"),
        (ValueError("bad value"), ServiceValidationError, "invalid_request"),
    ],
)
async def test_errors(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    client: MagicMock,
    service: str,
    data: dict[str, object],
    method: str,
    error: Exception,
    exception: type[Exception],
    key: str,
) -> None:
    """Test SDK errors become translated errors."""
    getattr(client, method).side_effect = error
    with pytest.raises(exception) as err:
        await hass.services.async_call(
            DOMAIN,
            service,
            {ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id, **data},
            blocking=True,
            return_response=service != SERVICE_RECALL,
        )
    assert isinstance(err.value, HomeAssistantError)
    assert err.value.translation_domain == DOMAIN
    assert err.value.translation_key == key


async def test_unknown_entry(hass: HomeAssistant, client: MagicMock) -> None:
    """Test an unknown config entry is refused."""
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_SEND,
            {ATTR_CONFIG_ENTRY_ID: "missing", "message": "Hi"},
            blocking=True,
        )


async def test_recall(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, client: MagicMock
) -> None:
    """Test opush.recall."""
    await hass.services.async_call(
        DOMAIN,
        SERVICE_RECALL,
        {ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id, "id": "garage"},
        blocking=True,
    )
    client.recall.assert_awaited_once_with("garage")


async def test_ask_answered(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    client: MagicMock,
    mock_question: MagicMock,
) -> None:
    """Test opush.ask returns the chosen option."""
    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_ASK,
        {
            ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id,
            "title": "Close the garage?",
            "message": "It has been open for 10 minutes.",
            "options": ["Close", "Leave"],
        },
        blocking=True,
        return_response=True,
    )
    assert response == {
        "status": "answered",
        "option": "Close",
        "option_index": 0,
        "text": None,
    }
    client.ask.assert_awaited_once_with(
        "Close the garage?",
        body="It has been open for 10 minutes.",
        options=["Close", "Leave"],
        allow_text=False,
        timeout=300,
    )
    mock_question.wait.assert_awaited_once_with(timeout=300)
    mock_question.cancel.assert_not_awaited()


async def test_ask_text(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    client: MagicMock,
    mock_question: MagicMock,
) -> None:
    """Test a typed answer."""
    mock_question.wait.return_value = question_state(
        option=None, index=None, text="Later"
    )
    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_ASK,
        {
            ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id,
            "title": "When?",
            "allow_text": True,
            "timeout": 60,
        },
        blocking=True,
        return_response=True,
    )
    assert response == {
        "status": "answered",
        "option": None,
        "option_index": None,
        "text": "Later",
    }
    client.ask.assert_awaited_once_with(
        "When?", body=None, options=None, allow_text=True, timeout=60
    )


async def test_ask_timeout(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    client: MagicMock,
    mock_question: MagicMock,
) -> None:
    """Test nobody answering: the question is removed and reported as expired."""
    mock_question.wait.return_value = question_state("pending")
    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_ASK,
        {
            ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id,
            "title": "Q?",
            "options": ["Yes"],
            "timeout": 120,
        },
        blocking=True,
        return_response=True,
    )
    assert response == {
        "status": "expired",
        "option": None,
        "option_index": None,
        "text": None,
    }
    mock_question.cancel.assert_awaited_once()


async def test_ask_expired_on_server(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    client: MagicMock,
    mock_question: MagicMock,
) -> None:
    """Test a question that expired on the server."""
    mock_question.wait.return_value = question_state("expired")
    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_ASK,
        {
            ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id,
            "title": "Q?",
            "options": ["Yes"],
        },
        blocking=True,
        return_response=True,
    )
    assert response is not None
    assert response["status"] == "expired"
    mock_question.cancel.assert_not_awaited()


async def test_ask_wait_error(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    client: MagicMock,
    mock_question: MagicMock,
) -> None:
    """Test an error while waiting cancels the question; cancel errors are ignored."""
    mock_question.wait.side_effect = OpushError("Request failed")
    mock_question.cancel.side_effect = OpushError("Request failed")
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            DOMAIN,
            SERVICE_ASK,
            {
                ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id,
                "title": "Q?",
                "options": ["Yes"],
            },
            blocking=True,
            return_response=True,
        )
    assert err.value.translation_key == "send_failed"
    mock_question.cancel.assert_awaited_once()


async def test_ask_cancelled(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    client: MagicMock,
    mock_question: MagicMock,
) -> None:
    """Test stopping the action cancels the question on the device."""
    waiting = asyncio.Event()

    async def _wait(timeout: float) -> None:
        waiting.set()
        await asyncio.sleep(3600)

    mock_question.wait.side_effect = _wait
    task = hass.async_create_task(
        hass.services.async_call(
            DOMAIN,
            SERVICE_ASK,
            {
                ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id,
                "title": "Q?",
                "options": ["Yes"],
            },
            blocking=True,
            return_response=True,
        )
    )
    await waiting.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    mock_question.cancel.assert_awaited_once()


async def test_ask_needs_answer(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, client: MagicMock
) -> None:
    """Test a question without options or text is refused."""
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN,
            SERVICE_ASK,
            {ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id, "title": "Q?"},
            blocking=True,
            return_response=True,
        )
    assert err.value.translation_key == "ask_needs_answer"
    client.ask.assert_not_awaited()


@pytest.mark.parametrize("timeout", [59, 3601])
async def test_ask_timeout_range(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    client: MagicMock,
    timeout: int,
) -> None:
    """Test the timeout limits."""
    with pytest.raises(probatio.Invalid):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_ASK,
            {
                ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id,
                "title": "Q?",
                "options": ["Yes"],
                "timeout": timeout,
            },
            blocking=True,
            return_response=True,
        )


async def test_ask_channel_refused(
    hass: HomeAssistant, mock_channel_entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    """Test questions can't go to a team channel."""
    await setup_integration(hass, mock_channel_entry)
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN,
            SERVICE_ASK,
            {
                ATTR_CONFIG_ENTRY_ID: mock_channel_entry.entry_id,
                "title": "Q?",
                "options": ["Yes"],
            },
            blocking=True,
            return_response=True,
        )
    assert err.value.translation_key == "ask_needs_device"
    mock_client.clients[0].ask.assert_not_awaited()


async def test_ask_requires_response(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, client: MagicMock
) -> None:
    """Test opush.ask must be called with a response."""
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_ASK,
            {
                ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id,
                "title": "Q?",
                "options": ["Yes"],
            },
            blocking=True,
        )


async def test_cancel_quietly_absorbs_cancel(
    hass: HomeAssistant, mock_question: MagicMock
) -> None:
    """Test cancelling the cancel request itself is ignored."""
    from custom_components.opush.services import _async_cancel_quietly

    mock_question.cancel = AsyncMock(side_effect=asyncio.CancelledError)
    await _async_cancel_quietly(mock_question)


@pytest.mark.parametrize("level", ["time_sensitive", "timeSensitive"])
async def test_send_level_spellings(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    client: MagicMock,
    level: str,
) -> None:
    """Test both spellings of the time-sensitive level reach the API as camelCase."""
    await hass.services.async_call(
        DOMAIN,
        SERVICE_SEND,
        {
            ATTR_CONFIG_ENTRY_ID: mock_config_entry.entry_id,
            "message": "Hi",
            "level": level,
        },
        blocking=True,
    )
    client.push.assert_awaited_once_with("Hi", level="timeSensitive")
