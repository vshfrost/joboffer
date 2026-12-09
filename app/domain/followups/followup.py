"""Правило follow-up: яким подачам потрібне нагадування і як дії користувача рухають стан.

Подача в статусі `applied` без відповіді через 7 днів від дня подачі (за Мадридом; або від останнього
«написав follow-up», або від кінця відкладення) потрапляє в список нагадувань. На одну подачу не більше
двох надісланих нагадувань, повторне — не раніше ніж через 7 днів після попереднього.
Час приходить явним `now`; домен нічого не читає з системи.
"""

from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum

from domain.applications.application import ApplicationStatus
from domain.identity.ids import UserId
from domain.shared.errors import InvalidValue
from domain.shared.local_time import MADRID, local_today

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
    """Куди слати нагадування користувачу: Telegram-чат (None — не підключено), @username для показу і перемикач."""

    chat_id: int | None = None
    followup_enabled: bool = True
    username: str | None = None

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
    try:
        return FollowupAction(value)
    except ValueError:
        allowed = ", ".join(action.value for action in FollowupAction)
        raise InvalidValue("action", f"Дія — одна з: {allowed}.") from None


def due_at(applied_on: date, state: FollowupState) -> datetime:
    """Найраніший момент, коли нагадування вже можна: усі «не раніше» разом, рахунок у абсолютних годинах."""
    start = datetime.combine(applied_on, time.min, tzinfo=MADRID).astimezone(UTC)
    anchor = start if state.followed_up_at is None else max(start, state.followed_up_at)
    moments = [anchor + FOLLOWUP_AFTER]
    if state.last_sent_at is not None:
        moments.append(state.last_sent_at + FOLLOWUP_AFTER)
    if state.snoozed_until is not None:
        moments.append(state.snoozed_until)
    return max(moments)


def is_due(
    status: ApplicationStatus, applied_on: date, state: FollowupState, now: datetime
) -> bool:
    if status is not ApplicationStatus.APPLIED:
        return False
    if state.reminders_sent >= MAX_REMINDERS:
        return False
    return now >= due_at(applied_on, state)


def days_since_applied(applied_on: date, now: datetime) -> int:
    return (local_today(now) - applied_on).days


def after_sent(state: FollowupState, now: datetime) -> FollowupState:
    return replace(state, reminders_sent=state.reminders_sent + 1, last_sent_at=now)


def after_followed_up(state: FollowupState, now: datetime) -> FollowupState:
    """Відлік 7 днів іде заново від `now`; лічильник надісланих не скидається, відкладення знімається."""
    return replace(state, followed_up_at=now, snoozed_until=None)


def after_snoozed(state: FollowupState, now: datetime) -> FollowupState:
    return replace(state, snoozed_until=now + FOLLOWUP_AFTER)
