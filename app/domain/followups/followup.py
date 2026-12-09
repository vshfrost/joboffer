"""Правило follow-up: яким подачам потрібне нагадування і як дії користувача рухають стан.

Подача в статусі `applied` без відповіді через 7 днів від дня подачі (за Мадридом; або від останнього
«написав follow-up», або від кінця відкладення) потрапляє в список нагадувань. На одну подачу не більше
двох надісланих нагадувань, повторне — не раніше ніж через 7 днів після попереднього.
Час приходить явним `now`; домен нічого не читає з системи.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum

from domain.applications.application import ApplicationStatus
from domain.identity.ids import UserId
from domain.shared.errors import InvalidValue

FOLLOWUP_AFTER = timedelta(days=7)
MAX_REMINDERS = 2


class FollowupAction(StrEnum):
    FOLLOWED_UP = "followed_up"
    REJECTED = "rejected"
    SNOOZE = "snooze"


@dataclass(frozen=True, slots=True)
class FollowupState:
    """Те, що follow-up знає про подачу понад саму подачу; без запису — нуль нагадувань."""

    reminders_sent: int = 0
    last_sent_at: datetime | None = None
    followed_up_at: datetime | None = None
    snoozed_until: datetime | None = None


@dataclass(frozen=True, slots=True)
class FollowupChannel:
    """Куди слати нагадування користувачу: Telegram-чат (None — не підключено) і перемикач."""

    chat_id: int | None = None
    followup_enabled: bool = True

    @property
    def active(self) -> bool:
        return self.chat_id is not None and self.followup_enabled


@dataclass(frozen=True, slots=True)
class FollowupCandidate:
    """Подача користувача з активним каналом: те, з чого видно, чи пора нагадувати."""

    user_id: UserId
    chat_id: int
    job_number: int
    title: str | None
    company: str | None
    status: ApplicationStatus
    applied_on: date
    state: FollowupState


@dataclass(frozen=True, slots=True)
class StoredAction:
    """Одноразовий `action_id` нагадування: чия подача, чи позначено надісланим, чи дію вже виконано."""

    action_id: str
    user_id: UserId
    job_number: int
    sent: bool
    used: bool


def parse_action(value: str) -> FollowupAction:
    """`InvalidValue` (поле `action`) — невідома дія."""
    raise InvalidValue("action", "stub")


def is_due(
    status: ApplicationStatus, applied_on: date, state: FollowupState, now: datetime
) -> bool:
    return False


def days_since_applied(applied_on: date, now: datetime) -> int:
    return 0


def after_sent(state: FollowupState, now: datetime) -> FollowupState:
    return state


def after_followed_up(state: FollowupState, now: datetime) -> FollowupState:
    return state


def after_snoozed(state: FollowupState, now: datetime) -> FollowupState:
    return state
