"""Пробний запит слагу керування джерелами: фейк, що запам'ятовує, про що питали."""

from collections.abc import Awaitable, Callable

from domain.sources.failure import FailureReason, SourceError
from domain.sources.kinds import Platform


class FakeProbe:
    """Пробний запит: слаг відомий, якщо його не названо в `failures`."""

    def __init__(self) -> None:
        self.checked: list[tuple[Platform, str]] = []
        self.failures: dict[tuple[Platform, str], FailureReason] = {}
        # Що відбувається посеред пробного запиту (напр. хтось додає ту саму компанію).
        self.during: dict[tuple[Platform, str], Callable[[], Awaitable[None]]] = {}

    async def check(self, platform: Platform, slug: str) -> None:
        self.checked.append((platform, slug))
        if (platform, slug) in self.during:
            await self.during[(platform, slug)]()
        if (platform, slug) in self.failures:
            raise SourceError(self.failures[(platform, slug)])
