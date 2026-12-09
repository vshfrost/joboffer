"""Прив'язка Telegram (домен): строк коду, @username, стан каналу."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from domain.followups.followup import FollowupChannel
from domain.followups.telegram import (
    LINK_CODE_TTL,
    LinkCode,
    TelegramStatus,
    parse_username,
    telegram_status,
)
from domain.identity.ids import UserId
from domain.shared.errors import InvalidValue

NOW = datetime(2026, 3, 2, 9, 0, tzinfo=UTC)
OWNER = UserId(UUID(int=1))


def code(*, used: bool = False, expires_in: timedelta = LINK_CODE_TTL) -> LinkCode:
    return LinkCode(user_id=OWNER, expires_at=NOW + expires_in, used=used)


def test_a_code_lives_fifteen_minutes() -> None:
    assert LINK_CODE_TTL.total_seconds() == 900


def test_a_fresh_code_is_usable() -> None:
    assert code().usable(NOW)


def test_a_code_is_usable_until_the_last_second_before_expiry() -> None:
    assert code().usable(NOW + LINK_CODE_TTL - timedelta(seconds=1))


def test_a_code_is_not_usable_at_the_moment_of_expiry() -> None:
    assert not code().usable(NOW + LINK_CODE_TTL)


def test_a_code_is_not_usable_after_expiry() -> None:
    assert not code().usable(NOW + LINK_CODE_TTL + timedelta(hours=1))


def test_a_used_code_is_not_usable_even_before_expiry() -> None:
    assert not code(used=True).usable(NOW)


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (None, None),
        ("", None),
        ("   ", None),
        ("bohdan_k", "bohdan_k"),
        ("@bohdan_k", "bohdan_k"),
        (" Bohdan_K9 ", "Bohdan_K9"),
        ("a" * 32, "a" * 32),
    ],
)
def test_a_username_is_normalised(given: str | None, expected: str | None) -> None:
    assert parse_username(given) == expected


@pytest.mark.parametrize(
    "bad", ["bohdan k", "бодя", "a" * 33, "@", "a-b", "@@a", "a@b"]
)
def test_a_malformed_username_is_rejected_at_the_field(bad: str) -> None:
    with pytest.raises(InvalidValue) as raised:
        parse_username(bad)
    assert raised.value.field == "username"


def test_a_channel_without_chat_or_code_is_not_connected() -> None:
    assert telegram_status(FollowupChannel(), None) is TelegramStatus.NOT_CONNECTED


def test_a_pending_code_without_chat_shows_as_pending() -> None:
    status = telegram_status(FollowupChannel(), NOW + LINK_CODE_TTL)
    assert status is TelegramStatus.PENDING


def test_a_chat_means_connected() -> None:
    assert (
        telegram_status(FollowupChannel(chat_id=111, username="bohdan_k"), None)
        is TelegramStatus.CONNECTED
    )


def test_a_chat_wins_over_a_pending_code() -> None:
    status = telegram_status(FollowupChannel(chat_id=111), NOW + LINK_CODE_TTL)
    assert status is TelegramStatus.CONNECTED


def test_turning_followups_off_does_not_disconnect() -> None:
    channel = FollowupChannel(chat_id=111, followup_enabled=False)
    assert telegram_status(channel, None) is TelegramStatus.CONNECTED
