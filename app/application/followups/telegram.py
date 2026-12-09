"""Use cases прив'язки Telegram: користувач (сесія) просить код і керує каналом; бот через автоматизацію
(сервісний токен) приносить код і chat_id."""

from collections.abc import Callable

from application.contracts.actor import Actor
from application.contracts.telegram import LinkCodeData, TelegramStateData
from application.ports.clock import Clock
from application.ports.followups import FollowupUnitOfWork
from application.ports.sessions import TokenGenerator
from domain.followups.telegram import TelegramStatus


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
        return LinkCodeData(code="", url="", expires_at=self._clock.now())

    async def state(self, actor: Actor) -> TelegramStateData:
        return TelegramStateData(
            status=TelegramStatus.NOT_CONNECTED,
            bot_configured=self._bot_username is not None,
            expires_at=None,
            username=None,
            followups_enabled=True,
        )

    async def disconnect(self, actor: Actor) -> TelegramStateData:
        return await self.state(actor)

    async def set_followups(self, actor: Actor, enabled: bool) -> TelegramStateData:
        return await self.state(actor)

    async def link(self, code: str, chat_id: int, username: str | None) -> None:
        return None
