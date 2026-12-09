"""Світ для сценаріїв follow-up: подачі двох користувачів у Postgres, канали Telegram задаються напряму в сховищі."""

from application.contracts.actor import Actor
from application.contracts.applications import ApplicationInput
from application.contracts.jobs import JobInput
from application.followups.use_cases import FollowupUseCases
from domain.followups.followup import FollowupChannel, FollowupState
from tests.support.applications import ApplicationWorld
from tests.support.sessions import SequentialTokens

WEB = "https://jobs.example.com"


class FollowupWorld:
    def __init__(self, core: ApplicationWorld) -> None:
        self.core = core
        self.followups = FollowupUseCases(
            core.uow_factory, core.clock, SequentialTokens(), WEB
        )

    def connect_telegram(
        self, actor: Actor, chat_id: int | None, *, enabled: bool = True
    ) -> None:
        async def save() -> None:
            async with self.core.uow_factory() as uow:
                await uow.followups.save_channel(
                    actor.user_id, FollowupChannel(chat_id, enabled)
                )
                await uow.commit()

        self.core.portal.call(save)

    def apply(self, actor: Actor, title: str, company: str, applied_on: str) -> int:
        added = self.core.portal.call(
            self.core.jobs.add_job,
            actor,
            JobInput(text=f"{title} at {company}", title=title, company=company),
        )
        self.core.portal.call(
            self.core.applications.mark_applied,
            actor,
            added.job_number,
            ApplicationInput(channel="email", applied_on=applied_on),
        )
        return added.job_number

    def state(self, actor: Actor, job: int) -> FollowupState:
        async def read() -> FollowupState:
            async with self.core.uow_factory() as uow:
                return await uow.followups.get_state(actor.user_id, job)

        return self.core.portal.call(read)
