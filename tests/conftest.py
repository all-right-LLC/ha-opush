"""Fixtures for the Opush tests."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from opush import Answer, PushResult, QuestionState
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.opush.const import CONF_CHANNEL, CONF_KEY, CONF_SERVER, DOMAIN
from homeassistant.core import HomeAssistant

KEY = "AbCdEfGhIjKlMnOpQrStUv"
SERVER = "https://opu.sh"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    enable_custom_integrations: None,
) -> None:
    """Enable custom integrations in every test."""


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a config entry for a device key."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Phone",
        unique_id=f"{SERVER}/{KEY}",
        data={CONF_KEY: KEY, CONF_SERVER: SERVER, CONF_CHANNEL: False},
    )


@pytest.fixture
def mock_channel_entry() -> MockConfigEntry:
    """Return a config entry for a team channel."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Team",
        unique_id=f"{SERVER}/c/{KEY}",
        data={CONF_KEY: KEY, CONF_SERVER: SERVER, CONF_CHANNEL: True},
    )


@pytest.fixture
def mock_check_server() -> Generator[AsyncMock]:
    """Make the health check succeed in setup and in the config flow."""
    with (
        patch(
            "custom_components.opush.async_check_server", return_value=True
        ) as mock_setup_check,
        patch(
            "custom_components.opush.config_flow.async_check_server",
            new=mock_setup_check,
        ),
    ):
        yield mock_setup_check


def question_state(
    status: str = "answered",
    option: str | None = "Close",
    index: int | None = 0,
    text: str | None = None,
) -> QuestionState:
    """Return a question state."""
    answer = (
        Answer(
            option=option, option_index=index, text=text, answered_at=datetime.now(UTC)
        )
        if status == "answered"
        else None
    )
    return QuestionState(
        question_id="q_1",
        status=status,
        title="Close the garage?",
        body=None,
        options=["Close", "Leave"],
        allow_text=False,
        created_at=None,
        expires_at=None,
        answer=answer,
        raw={},
    )


@pytest.fixture
def mock_question() -> MagicMock:
    """Return a question that gets answered."""
    question = MagicMock()
    question.id = "q_1"
    question.wait = AsyncMock(return_value=question_state())
    question.cancel = AsyncMock(return_value=question_state("cancelled"))
    return question


@pytest.fixture
def mock_client(mock_question: MagicMock) -> Generator[MagicMock]:
    """Mock the SDK client created for config entries."""
    clients: list[MagicMock] = []
    with patch("custom_components.opush.helpers.AsyncOpush") as client_class:

        def _new(*args: object, **kwargs: object) -> MagicMock:
            client = MagicMock()
            client.channel = kwargs.get("channel")
            client.push = AsyncMock(
                return_value=PushResult.from_dict(
                    {"code": 200, "message": "success", "timestamp": 1}
                )
            )
            client.recall = AsyncMock(
                return_value=PushResult.from_dict({"code": 200, "message": "success"})
            )
            client.ask = AsyncMock(return_value=mock_question)
            clients.append(client)
            return client

        client_class.side_effect = _new
        client_class.clients = clients
        yield client_class


async def setup_integration(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Set up the integration with an entry."""
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
