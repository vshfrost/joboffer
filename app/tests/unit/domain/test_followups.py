"""Правило follow-up (домен): статуси, 7 днів за Мадридом, відкладення, ліміт двох нагадувань, дії."""

from datetime import UTC, date, datetime, timedelta

import pytest

from domain.applications.application import ApplicationStatus
from domain.followups.followup import (
    FollowupAction,
    FollowupChannel,
    FollowupState,
    after_followed_up,
    after_sent,
    after_snoozed,
    days_since_applied,
    is_due,
    parse_action,
)
from domain.shared.errors import InvalidValue
from domain.shared.local_time import MADRID

S = ApplicationStatus
APPLIED_ON = date(
    2026, 3, 2
)  # початок цього дня за Мадридом — 2026-03-01T23:00Z (зима, UTC+1)
FRESH = FollowupState()
DAY = timedelta(days=1)
WEEK = 7 * DAY


def madrid(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d %H:%M").replace(tzinfo=MADRID)


def due(
    now: datetime,
    state: FollowupState = FRESH,
    status: ApplicationStatus = S.APPLIED,
    applied_on: date = APPLIED_ON,
) -> bool:
    return is_due(status, applied_on, state, now)


# --- статуси -----------------------------------------------------------------------------


def test_applied_after_a_week_is_due() -> None:
    assert due(madrid("2026-03-10 12:00"))


@pytest.mark.parametrize(
    "status", [s for s in ApplicationStatus if s is not ApplicationStatus.APPLIED]
)
def test_any_other_status_is_never_due(status: ApplicationStatus) -> None:
    assert not due(madrid("2026-06-01 12:00"), status=status)


# --- 7 днів і межі за Мадридом ------------------------------------------------------------


def test_exactly_seven_days_from_the_start_of_the_application_day_is_due() -> None:
    assert due(madrid("2026-03-09 00:00"))


def test_one_minute_before_seven_days_is_not_due() -> None:
    assert not due(madrid("2026-03-08 23:59"))


def test_six_days_and_23_hours_is_not_due_and_seven_days_is_due() -> None:
    start = madrid("2026-03-02 00:00")
    assert not due(start + 6 * DAY + timedelta(hours=23))
    assert due(start + 7 * DAY)


def test_same_day_is_not_due() -> None:
    assert not due(madrid("2026-03-02 23:59"))


def test_boundary_is_measured_from_madrid_midnight_not_utc_midnight() -> None:
    # 2026-03-08 23:30Z — у Мадриді вже 2026-03-09 00:30, тобто сім днів сплило;
    # 2026-03-08 22:30Z — ще 23:30 восьмого.
    assert due(datetime(2026, 3, 8, 23, 30, tzinfo=UTC))
    assert not due(datetime(2026, 3, 8, 22, 30, tzinfo=UTC))


def test_summer_time_boundary_uses_the_madrid_offset() -> None:
    # Літо: UTC+2, початок дня 2026-07-01 за Мадридом — 2026-06-30T22:00Z.
    applied_on = date(2026, 7, 1)
    assert not is_due(
        S.APPLIED, applied_on, FRESH, datetime(2026, 7, 7, 21, 59, tzinfo=UTC)
    )
    assert is_due(S.APPLIED, applied_on, FRESH, datetime(2026, 7, 7, 22, 0, tzinfo=UTC))


def test_days_since_applied_counts_madrid_calendar_days() -> None:
    assert days_since_applied(APPLIED_ON, madrid("2026-03-10 12:00")) == 8
    assert days_since_applied(APPLIED_ON, madrid("2026-03-09 00:00")) == 7
    # 23:30Z першого — у Мадриді вже друге: день подачі, нуль днів.
    assert days_since_applied(APPLIED_ON, datetime(2026, 3, 1, 23, 30, tzinfo=UTC)) == 0


# --- відкладення -------------------------------------------------------------------------


def test_snoozed_until_future_is_not_due() -> None:
    state = FollowupState(snoozed_until=madrid("2026-03-20 12:00"))
    assert not due(madrid("2026-03-20 11:59"), state)


def test_after_the_snooze_ends_it_is_due_again() -> None:
    state = FollowupState(snoozed_until=madrid("2026-03-20 12:00"))
    assert due(madrid("2026-03-20 12:00"), state)


def test_a_snooze_that_ends_before_the_week_is_up_does_not_make_it_due_earlier() -> (
    None
):
    state = FollowupState(snoozed_until=madrid("2026-03-03 12:00"))
    assert not due(madrid("2026-03-05 12:00"), state)


def test_snooze_sets_seven_days_from_now() -> None:
    now = madrid("2026-03-10 12:00")
    after = after_snoozed(FollowupState(reminders_sent=1), now)
    assert after.snoozed_until == now + WEEK
    assert after.reminders_sent == 1


# --- ліміт і інтервал нагадувань ---------------------------------------------------------------


def test_after_the_first_reminder_a_week_must_pass_again() -> None:
    sent = madrid("2026-03-10 12:00")
    state = FollowupState(reminders_sent=1, last_sent_at=sent)
    assert not due(sent + 6 * DAY + timedelta(hours=23), state)
    assert due(sent + WEEK, state)


def test_two_sent_reminders_mean_never_again() -> None:
    sent = madrid("2026-03-10 12:00")
    state = FollowupState(reminders_sent=2, last_sent_at=sent)
    assert not due(sent + WEEK, state)
    assert not due(sent + 365 * DAY, state)


def test_sent_adds_one_and_records_the_time() -> None:
    now = madrid("2026-03-10 12:00")
    once = after_sent(FRESH, now)
    assert (once.reminders_sent, once.last_sent_at) == (1, now)
    later = now + WEEK
    twice = after_sent(once, later)
    assert (twice.reminders_sent, twice.last_sent_at) == (2, later)


def test_sent_keeps_the_other_fields() -> None:
    followed = madrid("2026-03-09 09:00")
    state = FollowupState(followed_up_at=followed)
    assert after_sent(state, madrid("2026-03-10 12:00")).followed_up_at == followed


# --- «написав follow-up» ----------------------------------------------------------------------


def test_followed_up_restarts_the_seven_days_and_keeps_the_counter() -> None:
    now = madrid("2026-03-20 12:00")
    state = FollowupState(
        reminders_sent=1,
        last_sent_at=madrid("2026-03-10 12:00"),
        snoozed_until=madrid("2026-03-25 12:00"),
    )
    after = after_followed_up(state, now)
    assert after.followed_up_at == now
    assert after.reminders_sent == 1
    assert after.snoozed_until is None
    assert not due(now + 6 * DAY + timedelta(hours=23), after)
    assert due(now + WEEK, after)


def test_followed_up_does_not_lift_the_limit() -> None:
    now = madrid("2026-03-20 12:00")
    after = after_followed_up(FollowupState(reminders_sent=2), now)
    assert not due(now + 30 * DAY, after)


# --- дії ------------------------------------------------------------------------------------


@pytest.mark.parametrize("action", list(FollowupAction))
def test_every_known_action_parses(action: FollowupAction) -> None:
    assert parse_action(action.value) is action


@pytest.mark.parametrize("value", ["dance", "", "SNOOZE", "followed-up", " snooze"])
def test_unknown_action_is_invalid_at_the_action_field(value: str) -> None:
    with pytest.raises(InvalidValue) as caught:
        parse_action(value)
    assert caught.value.field == "action"


# --- канал -----------------------------------------------------------------------------------


def test_channel_is_active_only_with_chat_and_enabled_toggle() -> None:
    assert FollowupChannel(111).active
    assert not FollowupChannel(None).active
    assert not FollowupChannel(111, followup_enabled=False).active
    assert FollowupChannel().chat_id is None
    assert FollowupChannel().followup_enabled
