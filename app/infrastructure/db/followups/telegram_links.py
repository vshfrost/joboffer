"""TelegramLinkRepository на Postgres: у базі лише sha256-дайджест коду прив'язки."""

from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from domain.followups.telegram import LinkCode
from domain.identity.ids import UserId
from domain.identity.session import TokenDigest
from infrastructure.db.followups.tables import TelegramLinkCodeRow


class PostgresTelegramLinks:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(
        self, user_id: UserId, digest: TokenDigest, expires_at: datetime, now: datetime
    ) -> None:
        await self.cancel(user_id, now)
        self._session.add(
            TelegramLinkCodeRow(
                code_digest=digest.value,
                user_id=user_id.value,
                expires_at=expires_at,
                used_at=None,
            )
        )
        await self._session.flush()

    async def cancel(self, user_id: UserId, now: datetime) -> None:
        await self._session.execute(
            update(TelegramLinkCodeRow)
            .where(
                TelegramLinkCodeRow.user_id == user_id.value,
                TelegramLinkCodeRow.used_at.is_(None),
                TelegramLinkCodeRow.expires_at > now,
            )
            .values(expires_at=now)
        )

    async def find(self, digest: TokenDigest) -> LinkCode | None:
        row = await self._session.scalar(
            select(TelegramLinkCodeRow)
            .where(TelegramLinkCodeRow.code_digest == digest.value)
            .execution_options(populate_existing=True)
        )
        if row is None:
            return None
        return LinkCode(
            user_id=UserId(row.user_id),
            expires_at=row.expires_at,
            used=row.used_at is not None,
        )

    async def claim(self, digest: TokenDigest, now: datetime) -> bool:
        # Один UPDATE: паралельний запит чекає на рядок і після commit уже не підпадає під умову.
        claimed = await self._session.execute(
            update(TelegramLinkCodeRow)
            .where(
                TelegramLinkCodeRow.code_digest == digest.value,
                TelegramLinkCodeRow.used_at.is_(None),
            )
            .values(used_at=now)
            .returning(TelegramLinkCodeRow.code_digest)
        )
        return claimed.scalar_one_or_none() is not None

    async def pending_until(self, user_id: UserId, now: datetime) -> datetime | None:
        return await self._session.scalar(
            select(func.max(TelegramLinkCodeRow.expires_at)).where(
                TelegramLinkCodeRow.user_id == user_id.value,
                TelegramLinkCodeRow.used_at.is_(None),
                TelegramLinkCodeRow.expires_at > now,
            )
        )
