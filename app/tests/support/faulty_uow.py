"""Unit of work із несправністю: справжня транзакція Postgres, але на заданому джерелі користувача
запис стану чи коміт падає несподіваним винятком, а читання профілю користувача — так само.

Несправність — це збій інфраструктури посеред прогону: адаптер тут ні до чого."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from types import TracebackType
from typing import Any, Self

from domain.identity.ids import UserId
from domain.sources.kinds import SourceKind
from domain.sources.run import SourceRun, Subscription

Key = tuple[UserId, SourceKind, str]


@dataclass(slots=True)
class Fault:
    """`stage`: `import` — падає запис стану вдалого прогону (вакансії вже записані в транзакції),
    `commit` — падає коміт транзакції джерела. `before` виконується перед падінням."""

    stage: str
    before: Callable[[], Awaitable[None]] | None = None


class Faults:
    def __init__(self) -> None:
        self.sources: dict[Key, Fault] = {}
        self.profile_reads: set[UserId] = set()

    def of(self, subscription: Subscription) -> Fault | None:
        return self.sources.get(
            (subscription.user_id, subscription.kind, subscription.ref)
        )


class _Runs:
    def __init__(self, inner: Any, owner: FaultyUnitOfWork) -> None:
        self._inner = inner
        self._owner = owner

    async def save(self, subscription: Subscription, run: SourceRun) -> None:
        fault = self._owner.faults.of(subscription)
        # Стан збою (з кодом помилки) пишеться нормально: ламається лише запис вдалого прогону.
        if fault is not None and run.error is None:
            self._owner.doomed = fault.stage == "commit"
            if fault.stage == "import":
                if fault.before is not None:
                    await fault.before()
                raise RuntimeError("збій імпорту")
        await self._inner.save(subscription, run)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


class _Profiles:
    def __init__(self, inner: Any, faults: Faults) -> None:
        self._inner = inner
        self._faults = faults

    async def get(self, user_id: UserId) -> Any:
        if user_id in self._faults.profile_reads:
            raise RuntimeError("збій читання профілю")
        return await self._inner.get(user_id)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


class FaultyUnitOfWork:
    def __init__(self, inner: Any, faults: Faults) -> None:
        self._inner = inner
        self.faults = faults
        # Збережено вдалий прогін джерела з несправним комітом: наступний `commit` падає.
        self.doomed = False

    async def __aenter__(self) -> Self:
        await self._inner.__aenter__()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self._inner.__aexit__(exc_type, exc, traceback)

    async def commit(self) -> None:
        if self.doomed:
            raise RuntimeError("збій коміту")
        await self._inner.commit()

    @property
    def source_runs(self) -> _Runs:
        return _Runs(self._inner.source_runs, self)

    @property
    def profiles(self) -> _Profiles:
        return _Profiles(self._inner.profiles, self.faults)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def faulty(
    factory: Callable[[], Any], faults: Faults
) -> Callable[[], FaultyUnitOfWork]:
    return lambda: FaultyUnitOfWork(factory(), faults)
