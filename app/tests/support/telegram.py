"""Світ для сценаріїв прив'язки Telegram: use cases прив'язки поруч із follow-up на тому самому Postgres."""

from application.contracts.actor import Actor
from application.contracts.telegram import LinkCodeData, TelegramStateData
from application.followups.telegram import TelegramUseCases
from tests.support.followups import FollowupWorld
from tests.support.sessions import SequentialTokens


class TelegramWorld:
    def __init__(self, followups: FollowupWorld) -> None:
        self.followups = followups
        self.tokens = SequentialTokens()
        self.telegram = self.build("joboffer_bot")

    def build(self, bot: str | None) -> TelegramUseCases:
        core = self.followups.core
        return TelegramUseCases(core.uow_factory, core.clock, self.tokens, bot)

    def request_code(self, actor: Actor) -> LinkCodeData:
        return self.followups.core.portal.call(self.telegram.create_link_code, actor)

    def state(self, actor: Actor) -> TelegramStateData:
        return self.followups.core.portal.call(self.telegram.state, actor)

    def link(self, code: str, chat_id: int, username: str | None) -> None:
        self.followups.core.portal.call(self.telegram.link, code, chat_id, username)

    def disconnect(self, actor: Actor) -> None:
        self.followups.core.portal.call(self.telegram.disconnect, actor)

    def set_followups(self, actor: Actor, enabled: bool) -> None:
        self.followups.core.portal.call(self.telegram.set_followups, actor, enabled)
