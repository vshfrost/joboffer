"""Кроки для features/signup_invites.feature: use cases запрошень + Postgres через портал."""

import asyncio
import hashlib
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when

from application.contracts.invites import CheckInvite, InviteIssued, InviteStatus
from application.identity.invites import SignupInviteUseCases
from domain.identity.errors import TooManyAttempts
from domain.identity.signup import SignupMode
from domain.shared.errors import DomainError
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.support.clock import FakeClock
from tests.support.database import Database
from tests.support.ids import SequentialIds
from tests.support.sessions import SequentialTokens

scenarios("features/signup_invites.feature")


class Outcome:
    def __init__(self) -> None:
        self.issued: InviteIssued | None = None
        self.created_at: datetime | None = None
        self.status: InviteStatus | None = None
        self.redeemed = 0
        self.errors: list[DomainError] = []

    def run[T](
        self, portal: BlockingPortal, action: Callable[[], Awaitable[T]]
    ) -> T | None:
        try:
            return portal.call(action)
        except DomainError as error:
            self.errors.append(error)
            return None


class Settings:
    mode = SignupMode.CLOSED


@pytest.fixture
def outcome() -> Outcome:
    return Outcome()


@pytest.fixture
def settings() -> Settings:
    return Settings()


@pytest.fixture
def invites(
    uow_factory: UnitOfWorkFactory,
    clock: FakeClock,
    ids: SequentialIds,
    settings: Settings,
) -> SignupInviteUseCases:
    return SignupInviteUseCases(
        uow_factory, clock, ids, SequentialTokens(), settings.mode
    )


@given("реєстрація працює за запрошенням")
def signup_by_invite(settings: Settings) -> None:
    settings.mode = SignupMode.INVITE


@given("реєстрація закрита")
def signup_closed(settings: Settings) -> None:
    settings.mode = SignupMode.CLOSED


@when("оператор створює запрошення")
def operator_creates(
    portal: BlockingPortal,
    invites: SignupInviteUseCases,
    outcome: Outcome,
    clock: FakeClock,
) -> None:
    outcome.created_at = clock.now()
    outcome.issued = outcome.run(portal, invites.create)


def _check(
    portal: BlockingPortal,
    invites: SignupInviteUseCases,
    outcome: Outcome,
    token: str,
    client: str,
) -> None:
    command = CheckInvite(token=token, client=client)
    outcome.status = outcome.run(portal, lambda: invites.check(command))


@when(parsers.parse('я перевіряю запрошення з клієнта "{client}"'))
def check_issued(
    portal: BlockingPortal,
    invites: SignupInviteUseCases,
    outcome: Outcome,
    client: str,
) -> None:
    assert outcome.issued is not None
    _check(portal, invites, outcome, outcome.issued.token, client)


@when(parsers.parse('я перевіряю запрошення {count:d} разів з клієнта "{client}"'))
def check_many(
    portal: BlockingPortal,
    invites: SignupInviteUseCases,
    outcome: Outcome,
    count: int,
    client: str,
) -> None:
    assert outcome.issued is not None
    for _ in range(count):
        _check(portal, invites, outcome, outcome.issued.token, client)


@when(parsers.parse('я перевіряю токен "{token}" з клієнта "{client}"'))
def check_token(
    portal: BlockingPortal,
    invites: SignupInviteUseCases,
    outcome: Outcome,
    token: str,
    client: str,
) -> None:
    _check(portal, invites, outcome, token, client)


@when(parsers.parse('я перевіряю порожній токен з клієнта "{client}"'))
def check_empty(
    portal: BlockingPortal,
    invites: SignupInviteUseCases,
    outcome: Outcome,
    client: str,
) -> None:
    _check(portal, invites, outcome, "", client)


@when(
    parsers.parse('я перевіряю токен довжиною {size:d} символів з клієнта "{client}"')
)
def check_long(
    portal: BlockingPortal,
    invites: SignupInviteUseCases,
    outcome: Outcome,
    size: int,
    client: str,
) -> None:
    _check(portal, invites, outcome, "x" * size, client)


@when("я погашаю запрошення")
def redeem(
    portal: BlockingPortal, invites: SignupInviteUseCases, outcome: Outcome
) -> None:
    assert outcome.issued is not None
    token = outcome.issued.token
    outcome.run(portal, lambda: invites.redeem(token))


@when("запрошення погашають двоє одночасно")
def redeem_simultaneously(
    portal: BlockingPortal, invites: SignupInviteUseCases, outcome: Outcome
) -> None:
    assert outcome.issued is not None
    token = outcome.issued.token

    async def race() -> list[object]:
        return list(
            await asyncio.gather(
                invites.redeem(token), invites.redeem(token), return_exceptions=True
            )
        )

    results = portal.call(race)
    outcome.errors.extend(item for item in results if isinstance(item, DomainError))
    outcome.redeemed = sum(item is None for item in results)


@when(parsers.parse("минає {days:d} днів і {minutes:d} хвилина"))
def pass_days_and_minute(clock: FakeClock, days: int, minutes: int) -> None:
    clock.advance(timedelta(days=days, minutes=minutes))


@when(parsers.parse("минає {days:d} днів і {hours:d} години"))
def pass_days_and_hours(clock: FakeClock, days: int, hours: int) -> None:
    clock.advance(timedelta(days=days, hours=hours))


@when(parsers.parse("минає {minutes:d} хвилин"))
def pass_minutes(clock: FakeClock, minutes: int) -> None:
    clock.advance(timedelta(minutes=minutes))


@then("запрошення дійсне до 7 днів від створення")
def valid_for_seven_days(outcome: Outcome) -> None:
    assert outcome.errors == []
    assert outcome.created_at is not None
    assert outcome.status == InviteStatus(
        valid=True, expires_at=outcome.created_at + timedelta(days=7)
    )


@then("у сховищі запрошень лише sha256 токена")
def only_digest_stored(outcome: Outcome, db: Database) -> None:
    assert outcome.issued is not None
    token = outcome.issued.token
    assert token
    (row,) = db.rows("SELECT * FROM signup_invites")
    assert hashlib.sha256(token.encode()).hexdigest() in row
    assert token not in [str(value) for value in row]


@then(parsers.parse('отримую помилку "{code}"'))
def got_error(outcome: Outcome, code: str) -> None:
    assert [error.code for error in outcome.errors] == [code]


@then(parsers.parse('отримую помилку "{code}" з очікуванням {seconds:d} секунд'))
def got_throttled(outcome: Outcome, code: str, seconds: int) -> None:
    assert [error.code for error in outcome.errors] == [code]
    error = outcome.errors[0]
    assert isinstance(error, TooManyAttempts)
    assert error.retry_after == seconds


@then("запрошення погашене рівно один раз")
def redeemed_once(outcome: Outcome) -> None:
    assert outcome.redeemed == 1


@then("жодної помилки")
def no_errors(outcome: Outcome) -> None:
    assert outcome.errors == []
