"""Shared fixtures and helpers."""

import pytest


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Let Home Assistant load this integration in every test."""


STATION = "KTEST123"
KEY = "secretkey"


def mock_wu(aioclient_mock, text: str = "success", **kwargs) -> None:
    """Answer WU uploads with the given reply."""
    from custom_components.wunderground_post.wu import URL

    aioclient_mock.get(URL, text=text, **kwargs)


def sent_params(aioclient_mock) -> list[dict[str, str]]:
    """Return the query of each upload made so far."""
    return [dict(call[1].query) for call in aioclient_mock.mock_calls]
