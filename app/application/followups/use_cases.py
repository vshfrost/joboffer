"""Use cases follow-up для зовнішньої автоматизації (HTTP із сервісним токеном).

Дія приходить за одноразовим `action_id`, а не від користувача із сесією: потрібну подачу й
користувача визначає сам `action_id`.
"""

from collections.abc import Callable, Sequence

from application.contracts.followups import DueUserData, FollowupActionData
from application.ports.clock import Clock
from application.ports.followups import FollowupUnitOfWork
from application.ports.sessions import TokenGenerator
from domain.shared.errors import InvalidValue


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
        """Нагадування, які пора надіслати, згруповані за користувачем."""
        return ()

    async def mark_sent(self, action_ids: Sequence[str]) -> None:
        """Усі або жодного."""

    async def act(self, action_id: str, action: str) -> FollowupActionData:
        raise InvalidValue("action", "заглушка: дію ще не реалізовано")
