"""Use cases follow-up для зовнішньої автоматизації (HTTP із сервісним токеном).

Дія приходить за одноразовим `action_id`, а не від користувача із сесією: потрібну подачу й
користувача визначає сам `action_id`.
"""

from collections.abc import Callable, Sequence
from datetime import datetime

from application.contracts.followups import (
    DueItemData,
    DueUserData,
    FollowupActionData,
)
from application.ports.clock import Clock
from application.ports.followups import FollowupUnitOfWork
from application.ports.sessions import TokenGenerator
from domain.applications.application import ApplicationStatus, check_transition
from domain.followups.errors import (
    ActionAlreadySent,
    ActionAlreadyUsed,
    TransitionNotAllowed,
)
from domain.followups.followup import (
    FollowupAction,
    StoredAction,
    after_followed_up,
    after_sent,
    after_snoozed,
    days_since_applied,
    is_due,
    parse_action,
)
from domain.identity.ids import UserId
from domain.shared.errors import InvalidValue, NotFound
from domain.shared.problems import Problems


class FollowupUseCases:
    def __init__(
        self,
        unit_of_work: Callable[[], FollowupUnitOfWork],
        clock: Clock,
        tokens: TokenGenerator,
        web_public_url: str,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._clock = clock
        self._tokens = tokens
        self._web_url = web_public_url.rstrip("/")

    async def due(self) -> tuple[DueUserData, ...]:
        """Нагадування, які пора надіслати, згруповані за користувачем (у відповіді лише чат).

        Кожній подачі дається одноразовий `action_id`; поки нагадування не надіслано й не оброблено,
        повторний виклик повертає той самий."""
        now = self._clock.now()
        grouped: dict[UserId, tuple[int, list[DueItemData]]] = {}
        async with self._unit_of_work() as uow:
            for found in await uow.followups.candidates():
                if not is_due(found.status, found.applied_on, found.state, now):
                    continue
                action_id = await uow.followups.issue_action(
                    found.user_id, found.job_number, self._tokens.new(), now
                )
                item = DueItemData(
                    action_id=action_id,
                    job_number=found.job_number,
                    title=found.title,
                    company=found.company,
                    days_since_applied=days_since_applied(found.applied_on, now),
                    job_url=f"{self._web_url}/vacancies/{found.job_number}",
                )
                grouped.setdefault(found.user_id, (found.chat_id, []))[1].append(item)
            await uow.commit()
        return tuple(
            DueUserData(chat_id=chat_id, items=tuple(items))
            for chat_id, items in grouped.values()
        )

    async def mark_sent(self, action_ids: Sequence[str]) -> None:
        """Нагадування надіслано: лічильник +1 і час. Усі або жодного: `InvalidFields` — невідомий чи
        повторений у запиті id (поле `action_ids.N`), `ActionAlreadySent` — id уже позначено."""
        async with self._unit_of_work() as uow:
            stored = await uow.followups.get_actions(action_ids)
            problems = Problems()
            seen: set[str] = set()
            for position, action_id in enumerate(action_ids):
                field = f"action_ids.{position}"
                if action_id not in stored:
                    problems.add(field, "Невідомий action_id.")
                elif action_id in seen:
                    problems.add(field, "action_id повторюється в запиті.")
                seen.add(action_id)
            problems.raise_if_any()
            if any(stored[action_id].sent for action_id in action_ids):
                raise ActionAlreadySent("Нагадування вже позначено надісланим.")
            now = self._clock.now()
            for action_id in action_ids:
                found = stored[action_id]
                state = await uow.followups.get_state(found.user_id, found.job_number)
                await uow.followups.save_state(
                    found.user_id, found.job_number, after_sent(state, now)
                )
                await uow.followups.mark_sent(action_id, now)
            await uow.commit()

    async def act(self, action_id: str, action: str) -> FollowupActionData:
        """Дія користувача з нагадування; `action_id` одноразовий.

        `InvalidValue` — невідома дія, `NotFound` — невідомий id, `ActionAlreadyUsed` — id уже
        використано, `TransitionNotAllowed` — `rejected` суперечить переходам статусів. Помилка
        нічого не змінює і id не «спалює»."""
        parsed = parse_action(action)
        async with self._unit_of_work() as uow:
            found = (await uow.followups.get_actions([action_id])).get(action_id)
            if found is None:
                raise NotFound("Нагадування з таким action_id нема.")
            now = self._clock.now()
            # Спершу позначаємо id використаним: паралельний запит із тим самим id чекає цей рядок
            # і далі бачить «використано»; помилка нижче відкотить і це.
            if not await uow.followups.claim_action(action_id, now):
                raise ActionAlreadyUsed("Цю дію з нагадування вже виконано.")
            current = await uow.applications.get(found.user_id, found.job_number)
            if current is None:
                raise NotFound(f"Подачі на вакансію {found.job_number} нема.")
            status = current.status
            if parsed is FollowupAction.REJECTED:
                status = await self._reject(uow, found, current.status, now)
            else:
                state = await uow.followups.get_state(found.user_id, found.job_number)
                moved = (
                    after_followed_up(state, now)
                    if parsed is FollowupAction.FOLLOWED_UP
                    else after_snoozed(state, now)
                )
                await uow.followups.save_state(found.user_id, found.job_number, moved)
            await uow.commit()
        return FollowupActionData(
            action=parsed, job_number=found.job_number, status=status
        )

    @staticmethod
    async def _reject(
        uow: FollowupUnitOfWork,
        found: StoredAction,
        current: ApplicationStatus,
        now: datetime,
    ) -> ApplicationStatus:
        try:
            changes = check_transition(current, ApplicationStatus.REJECTED)
        except InvalidValue as error:
            raise TransitionNotAllowed(error.message) from error
        if not changes:
            return current
        moved = await uow.applications.set_status(
            found.user_id, found.job_number, ApplicationStatus.REJECTED, now
        )
        return moved.status
