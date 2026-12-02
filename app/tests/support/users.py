"""Користувачі-власники даних у сценаріях: у Postgres кожен рядок вакансії чи профілю посилається на `users`."""

from datetime import datetime

from anyio.from_thread import BlockingPortal

from domain.identity.email import Email
from domain.identity.ids import UserId
from domain.identity.password import PasswordHash
from domain.identity.user import DisplayName, User
from infrastructure.db.unit_of_work import UnitOfWorkFactory


def create_user(
    portal: BlockingPortal,
    uow_factory: UnitOfWorkFactory,
    user_id: UserId,
    name: str,
    now: datetime,
) -> None:
    user = User.register(
        id=user_id,
        email=Email(f"{user_id.value}@example.com"),
        display_name=DisplayName(name),
        password_hash=PasswordHash("fake$0001$existing"),
        now=now,
    )

    async def add() -> None:
        async with uow_factory() as uow:
            await uow.users.add(user)
            await uow.commit()

    portal.call(add)
