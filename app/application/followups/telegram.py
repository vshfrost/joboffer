"""Use cases прив'язки Telegram: користувач (сесія) просить код і керує каналом; бот через автоматизацію
(сервісний токен) приносить код і chat_id."""

from collections.abc import Callable
from dataclasses import replace

from application.contracts.actor import Actor
from application.contracts.telegram import LinkCodeData, TelegramStateData
from application.ports.clock import Clock
from application.ports.followups import FollowupUnitOfWork
from application.ports.sessions import TokenGenerator
from domain.followups.errors import (
    ChatAlreadyLinked,
    LinkCodeGone,
    TelegramNotConfigured,
)
from domain.followups.followup import FollowupChannel
from domain.followups.telegram import (
    LINK_CODE_TTL,
    TelegramStatus,
    parse_username,
    telegram_status,
)
from domain.identity.session import TokenDigest
from domain.shared.errors import NotFound

NOT_CONFIGURED = "Бот Telegram ще не налаштований: на сервері не задано імʼя бота."
CODE_GONE = "Код прив'язки вже використано, скасовано або його строк минув."
CHAT_TAKEN = "Цей чат Telegram уже підключено до іншого користувача."


class TelegramUseCases:
    def __init__(
        self,
        unit_of_work: Callable[[], FollowupUnitOfWork],
        clock: Clock,
        tokens: TokenGenerator,
        bot_username: str | None,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._clock = clock
        self._tokens = tokens
        self._bot_username = bot_username

    async def create_link_code(self, actor: Actor) -> LinkCodeData:
        """Новий код на 15 хвилин; попередній невикористаний скасовується. У базі лише дайджест, сам код
        видно тільки в цій відповіді. `TelegramNotConfigured` — бота на сервері нема."""
        if self._bot_username is None:
            raise TelegramNotConfigured(NOT_CONFIGURED)
        now = self._clock.now()
        code = self._tokens.new()
        expires_at = now + LINK_CODE_TTL
        async with self._unit_of_work() as uow:
            await uow.telegram_links.add(
                actor.user_id, TokenDigest.from_token(code), expires_at, now
            )
            await uow.commit()
        return LinkCodeData(
            code=code,
            url=f"https://t.me/{self._bot_username}?start={code}",
            expires_at=expires_at,
        )

    async def state(self, actor: Actor) -> TelegramStateData:
        async with self._unit_of_work() as uow:
            return await self._state(uow, actor)

    async def disconnect(self, actor: Actor) -> TelegramStateData:
        """Чат і імʼя прибираються, живі коди скасовуються; перемикач follow-up лишається. Без підключення
        — не помилка."""
        async with self._unit_of_work() as uow:
            channel = await uow.followups.get_channel(actor.user_id)
            await uow.followups.save_channel(
                actor.user_id,
                FollowupChannel(
                    chat_id=None,
                    username=None,
                    followup_enabled=channel.followup_enabled,
                ),
            )
            await uow.telegram_links.cancel(actor.user_id, self._clock.now())
            await uow.commit()
            return await self._state(uow, actor)

    async def set_followups(self, actor: Actor, enabled: bool) -> TelegramStateData:
        async with self._unit_of_work() as uow:
            channel = await uow.followups.get_channel(actor.user_id)
            await uow.followups.save_channel(
                actor.user_id, replace(channel, followup_enabled=enabled)
            )
            await uow.commit()
            return await self._state(uow, actor)

    async def link(self, code: str, chat_id: int, username: str | None) -> None:
        """Бот приніс код і чат: чат прив'язується до власника коду. `NotFound` — коду нема,
        `LinkCodeGone` — використано, скасовано чи прострочено, `ChatAlreadyLinked` — чат уже в іншого
        користувача. Та сама людина з тим самим чатом — успіх. Помилка нічого не змінює."""
        name = parse_username(username)
        digest = TokenDigest.from_token(code)
        now = self._clock.now()
        async with self._unit_of_work() as uow:
            stored = await uow.telegram_links.find(digest)
            if stored is None:
                raise NotFound("Код не знайдено.")
            if not stored.usable(now):
                raise LinkCodeGone(CODE_GONE)
            owner = await uow.followups.user_of_chat(chat_id)
            if owner is not None and owner != stored.user_id:
                raise ChatAlreadyLinked(CHAT_TAKEN)
            if not await uow.telegram_links.claim(digest, now):
                raise LinkCodeGone(CODE_GONE)
            channel = await uow.followups.get_channel(stored.user_id)
            await uow.followups.save_channel(
                stored.user_id, replace(channel, chat_id=chat_id, username=name)
            )
            await uow.commit()

    async def _state(self, uow: FollowupUnitOfWork, actor: Actor) -> TelegramStateData:
        channel = await uow.followups.get_channel(actor.user_id)
        pending_until = await uow.telegram_links.pending_until(
            actor.user_id, self._clock.now()
        )
        status = telegram_status(channel, pending_until)
        return TelegramStateData(
            status=status,
            bot_configured=self._bot_username is not None,
            expires_at=pending_until if status is TelegramStatus.PENDING else None,
            username=channel.username if status is TelegramStatus.CONNECTED else None,
            followups_enabled=channel.followup_enabled,
        )
