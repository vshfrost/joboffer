"""Джерела-сценарії для прогону: адаптер віддає вакансії цілі чи падає з потрібним кодом; сховище — справжній Postgres."""

from collections.abc import Awaitable, Callable, Iterable

from application.ports.job_sources import Keep
from domain.sources.failure import FailureReason, SourceError
from domain.sources.kinds import Platform, SourceKind
from domain.sources.posting import Posting
from domain.sources.target import SourceTarget


class ScriptedSource:
    """Адаптер-сценарій: віддає вакансії цілі чи кидає `SourceError`; запам'ятовує, що читали.
    `uses_keep` — як SmartRecruiters: віддає лише вакансії, що пройшли `keep`, і запам'ятовує їх."""

    def __init__(self, reads: list[SourceTarget], *, uses_keep: bool = False) -> None:
        self._reads = reads
        self._uses_keep = uses_keep
        # target.ref → назви, що пройшли `keep` (лише для `uses_keep`).
        self.kept: dict[str, list[str]] = {}
        self.postings: dict[str, list[Posting]] = {}
        self.failures: dict[str, FailureReason] = {}
        # Несподіваний збій читання: не `SourceError`, а будь-який інший виняток.
        self.crashes: dict[str, Exception] = {}
        # Що виконати посеред читання цілі (напр. запустити ще один прогін).
        self.during: dict[str, Callable[[], Awaitable[None]]] = {}

    async def fetch(
        self, target: SourceTarget, keep: Keep | None = None
    ) -> list[Posting]:
        self._reads.append(target)
        if target.ref in self.during:
            await self.during[target.ref]()
        if target.ref in self.crashes:
            raise self.crashes[target.ref]
        if target.ref in self.failures:
            raise SourceError(self.failures[target.ref])
        postings = list(self.postings.get(target.ref, []))
        if self._uses_keep and keep is not None:
            postings = [posting for posting in postings if keep(posting)]
            self.kept[target.ref] = [posting.title for posting in postings]
        return postings


def registry(
    kinds: Iterable[SourceKind], reads: list[SourceTarget]
) -> dict[SourceKind, ScriptedSource]:
    return {
        kind: ScriptedSource(reads, uses_keep=kind is Platform.SMARTRECRUITERS)
        for kind in kinds
    }
