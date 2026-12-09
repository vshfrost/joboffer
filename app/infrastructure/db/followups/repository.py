"""FollowupRepository на Postgres.

Подача — за номером вакансії користувача: він зводиться до UUID вакансії через `jobs` з фільтром
за користувачем, тож чужа й неіснуюча не відрізняються. Один «живий» `action_id` на подачу
гарантує частковий унікальний індекс, а не перевірка в коді.
"""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from domain.applications.application import ApplicationStatus
from domain.followups.errors import ChatAlreadyLinked
from domain.followups.followup import (
    FollowupCandidate,
    FollowupChannel,
    FollowupState,
    StoredAction,
)
from domain.identity.ids import UserId
from infrastructure.db.applications.tables import ApplicationRow
from infrastructure.db.followups.tables import (
    FollowupActionRow,
    FollowupChannelRow,
    FollowupStateRow,
)
from infrastructure.db.jobs.tables import JobRow


class PostgresFollowups:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_channel(self, user_id: UserId) -> FollowupChannel:
        row = await self._session.get(
            FollowupChannelRow, user_id.value, populate_existing=True
        )
        if row is None:
            return FollowupChannel()
        return FollowupChannel(
            chat_id=row.telegram_chat_id,
            followup_enabled=row.followup_enabled,
            username=row.telegram_username,
        )

    async def save_channel(self, user_id: UserId, channel: FollowupChannel) -> None:
        values = {
            "telegram_chat_id": channel.chat_id,
            "telegram_username": channel.username,
            "followup_enabled": channel.followup_enabled,
        }
        try:
            await self._session.execute(
                pg_insert(FollowupChannelRow)
                .values(user_id=user_id.value, **values)
                .on_conflict_do_update(
                    index_elements=[FollowupChannelRow.user_id], set_=values
                )
            )
        except IntegrityError as error:
            # Паралельна прив'язка того самого чату: програє той, хто другий (унікальний індекс чату).
            if "telegram_chat_id" in str(error.orig):
                raise ChatAlreadyLinked(
                    "Цей чат Telegram уже підключено до іншого користувача."
                ) from error
            raise

    async def user_of_chat(self, chat_id: int) -> UserId | None:
        owner = await self._session.scalar(
            select(FollowupChannelRow.user_id).where(
                FollowupChannelRow.telegram_chat_id == chat_id
            )
        )
        return None if owner is None else UserId(owner)

    async def candidates(self) -> list[FollowupCandidate]:
        found = await self._session.execute(
            select(
                ApplicationRow.user_id,
                FollowupChannelRow.telegram_chat_id,
                JobRow.job_number,
                JobRow.title,
                JobRow.company,
                ApplicationRow.status,
                ApplicationRow.applied_on,
                FollowupStateRow.reminders_sent,
                FollowupStateRow.last_sent_at,
                FollowupStateRow.followed_up_at,
                FollowupStateRow.snoozed_until,
            )
            .join(JobRow, JobRow.id == ApplicationRow.job_id)
            .join(
                FollowupChannelRow, FollowupChannelRow.user_id == ApplicationRow.user_id
            )
            .outerjoin(
                FollowupStateRow, FollowupStateRow.job_id == ApplicationRow.job_id
            )
            .where(
                ApplicationRow.status == ApplicationStatus.APPLIED.value,
                FollowupChannelRow.telegram_chat_id.is_not(None),
                FollowupChannelRow.followup_enabled.is_(True),
            )
            .order_by(
                ApplicationRow.user_id, ApplicationRow.applied_on, JobRow.job_number
            )
        )
        return [
            FollowupCandidate(
                user_id=UserId(row.user_id),
                chat_id=int(row.telegram_chat_id),
                job_number=row.job_number,
                title=row.title,
                company=row.company,
                status=ApplicationStatus(row.status),
                applied_on=row.applied_on,
                state=FollowupState(
                    reminders_sent=row.reminders_sent or 0,
                    last_sent_at=row.last_sent_at,
                    followed_up_at=row.followed_up_at,
                    snoozed_until=row.snoozed_until,
                ),
            )
            for row in found
        ]

    async def get_state(self, user_id: UserId, job_number: int) -> FollowupState:
        job_id = await self._job_id(user_id, job_number)
        row = await self._session.get(FollowupStateRow, job_id, populate_existing=True)
        if row is None:
            return FollowupState()
        return FollowupState(
            reminders_sent=row.reminders_sent,
            last_sent_at=row.last_sent_at,
            followed_up_at=row.followed_up_at,
            snoozed_until=row.snoozed_until,
        )

    async def save_state(
        self, user_id: UserId, job_number: int, state: FollowupState
    ) -> None:
        job_id = await self._job_id(user_id, job_number)
        values = {
            "reminders_sent": state.reminders_sent,
            "last_sent_at": state.last_sent_at,
            "followed_up_at": state.followed_up_at,
            "snoozed_until": state.snoozed_until,
        }
        await self._session.execute(
            pg_insert(FollowupStateRow)
            .values(job_id=job_id, user_id=user_id.value, **values)
            .on_conflict_do_update(
                index_elements=[FollowupStateRow.job_id], set_=values
            )
        )

    async def issue_action(
        self, user_id: UserId, job_number: int, action_id: str, now: datetime
    ) -> str:
        job_id = await self._job_id(user_id, job_number)
        pending = (
            FollowupActionRow.job_id == job_id,
            FollowupActionRow.sent_at.is_(None),
            FollowupActionRow.used_at.is_(None),
        )
        await self._session.execute(
            pg_insert(FollowupActionRow)
            .values(
                action_id=action_id,
                job_id=job_id,
                user_id=user_id.value,
                created_at=now,
            )
            .on_conflict_do_nothing(
                index_elements=[FollowupActionRow.job_id],
                index_where=FollowupActionRow.sent_at.is_(None)
                & FollowupActionRow.used_at.is_(None),
            )
        )
        current = await self._session.scalar(
            select(FollowupActionRow.action_id).where(*pending)
        )
        if current is None:
            raise LookupError(f"Нагадування для вакансії {job_number} нема.")
        return current

    async def get_actions(self, action_ids: Sequence[str]) -> dict[str, StoredAction]:
        found = await self._session.execute(
            select(
                FollowupActionRow.action_id,
                FollowupActionRow.user_id,
                JobRow.job_number,
                FollowupActionRow.sent_at,
                FollowupActionRow.used_at,
            )
            .join(JobRow, JobRow.id == FollowupActionRow.job_id)
            .where(FollowupActionRow.action_id.in_(list(action_ids)))
        )
        return {
            row.action_id: StoredAction(
                action_id=row.action_id,
                user_id=UserId(row.user_id),
                job_number=row.job_number,
                sent=row.sent_at is not None,
                used=row.used_at is not None,
            )
            for row in found
        }

    async def mark_sent(self, action_id: str, now: datetime) -> None:
        await self._session.execute(
            update(FollowupActionRow)
            .where(FollowupActionRow.action_id == action_id)
            .values(sent_at=now)
        )

    async def claim_action(self, action_id: str, now: datetime) -> bool:
        claimed = await self._session.execute(
            update(FollowupActionRow)
            .where(
                FollowupActionRow.action_id == action_id,
                FollowupActionRow.used_at.is_(None),
            )
            .values(used_at=now)
            .returning(FollowupActionRow.action_id)
        )
        return claimed.scalar_one_or_none() is not None

    async def _job_id(self, user_id: UserId, job_number: int) -> UUID:
        job_id = await self._session.scalar(
            select(JobRow.id).where(
                JobRow.user_id == user_id.value, JobRow.job_number == job_number
            )
        )
        if job_id is None:
            raise LookupError(f"Вакансії {job_number} нема.")
        return job_id
