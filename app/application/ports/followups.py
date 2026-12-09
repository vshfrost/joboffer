"""Порти контексту followups: репозиторій стану, каналу й одноразових дій нагадувань.

Подача — за номером вакансії в межах користувача (`job_number`), як і в `ApplicationRepository`.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from application.ports.applications import ApplicationRepository
from application.ports.unit_of_work import UnitOfWork
from domain.followups.followup import (
    FollowupCandidate,
    FollowupChannel,
    FollowupState,
    StoredAction,
)
from domain.followups.telegram import LinkCode
from domain.identity.ids import UserId
from domain.identity.session import TokenDigest


class FollowupRepository(Protocol):
    async def get_channel(self, user_id: UserId) -> FollowupChannel:
        """Стан каналу користувача; запису нема — канал не підключено."""
        ...

    async def save_channel(self, user_id: UserId, channel: FollowupChannel) -> None:
        """Зберігає канал. `ChatAlreadyLinked` — цей чат уже в іншого користувача."""
        ...

    async def user_of_chat(self, chat_id: int) -> UserId | None:
        """Кому належить чат; `None` — вільний."""
        ...

    async def candidates(self) -> list[FollowupCandidate]:
        """Подачі в статусі `applied` усіх користувачів з активним каналом (чат є, follow-up
        увімкнено), зі станом follow-up; правило due застосовує домен."""
        ...

    async def get_state(self, user_id: UserId, job_number: int) -> FollowupState: ...

    async def save_state(
        self, user_id: UserId, job_number: int, state: FollowupState
    ) -> None:
        """Подача має бути."""
        ...

    async def issue_action(
        self, user_id: UserId, job_number: int, action_id: str, now: datetime
    ) -> str:
        """`action_id` поточного нагадування подачі: ще не надісланий і не використаний лишається
        тим самим, інакше записується `action_id`, що його дали. Повертає чинний."""
        ...

    async def get_actions(self, action_ids: Sequence[str]) -> dict[str, StoredAction]:
        """Відомі з переданих; невідомих у відповіді нема."""
        ...

    async def mark_sent(self, action_id: str, now: datetime) -> None: ...

    async def claim_action(self, action_id: str, now: datetime) -> bool:
        """Позначає використаним; False — уже використаний (нічого не змінено)."""
        ...


class TelegramLinkRepository(Protocol):
    """Одноразові коди прив'язки Telegram: сховище знає лише sha256-дайджест коду."""

    async def add(
        self, user_id: UserId, digest: TokenDigest, expires_at: datetime, now: datetime
    ) -> None:
        """Новий код користувача; його попередні невикористані скасовуються (строк стає `now`)."""
        ...

    async def cancel(self, user_id: UserId, now: datetime) -> None:
        """Скасовує невикористані коди користувача."""
        ...

    async def find(self, digest: TokenDigest) -> LinkCode | None: ...

    async def claim(self, digest: TokenDigest, now: datetime) -> bool:
        """Позначає використаним; False — уже використаний (нічого не змінено)."""
        ...

    async def pending_until(self, user_id: UserId, now: datetime) -> datetime | None:
        """Коли спливає живий код користувача; `None` — живого коду нема."""
        ...


class FollowupUnitOfWork(UnitOfWork, Protocol):
    @property
    def followups(self) -> FollowupRepository: ...

    @property
    def telegram_links(self) -> TelegramLinkRepository: ...

    @property
    def applications(self) -> ApplicationRepository: ...
