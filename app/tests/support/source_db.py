"""Джерела користувачів у Postgres сценарію: передумови (підписки, стани) і перевірки того, що лежить у базі.

Методи `a…` — async, для викликів зсередини event loop порталу (скажімо, посеред читання джерела);
решта — синхронні обгортки над ними."""

from datetime import datetime
from typing import Any

from anyio.from_thread import BlockingPortal
from sqlalchemy import text

from domain.identity.ids import UserId
from domain.sources.failure import FailureReason
from domain.sources.ids import SourceId
from domain.sources.importing import ImportSummary
from domain.sources.kinds import FeedSource, Platform
from domain.sources.manage import Company, Feed
from domain.sources.run import SourceRun, Subscription
from infrastructure.db.unit_of_work import UnitOfWorkFactory

RUNS = (
    "SELECT ran_at, found, imported, filtered, duplicate, completed, error "
    "FROM {table} WHERE {key} = :id"
)


class SourceDb:
    def __init__(self, portal: BlockingPortal, uow_factory: UnitOfWorkFactory) -> None:
        self._portal = portal
        self._uow_factory = uow_factory

    async def _rows(self, sql: str, **params: Any) -> list[tuple[Any, ...]]:
        async with self._uow_factory() as uow:
            result = await uow.session.execute(text(sql), params)
            return [tuple(row) for row in result]

    # --- передумови -----------------------------------------------------------------------

    def add(self, sub: Subscription, enabled: bool) -> None:
        self._portal.call(self.aadd, sub, enabled)

    async def aadd(self, sub: Subscription, enabled: bool) -> None:
        async with self._uow_factory() as uow:
            if isinstance(sub.kind, Platform):
                company = Company(sub.id, sub.kind, sub.ref, sub.name, enabled)
                await uow.source_catalog.add_company(sub.user_id, company)
            else:
                feed = Feed(sub.id, sub.kind, sub.ref, enabled)
                await uow.source_catalog.add_feed(sub.user_id, feed)
            await uow.commit()

    def disable(self, sub: Subscription) -> None:
        self._portal.call(self._disable, sub)

    async def _disable(self, sub: Subscription) -> None:
        async with self._uow_factory() as uow:
            if isinstance(sub.kind, Platform):
                await uow.source_catalog.set_company_enabled(sub.user_id, sub.id, False)
            else:
                await uow.source_catalog.set_feed_enabled(sub.user_id, sub.id, False)
            await uow.commit()

    def save_run(self, sub_id: SourceId, run: SourceRun) -> None:
        self._portal.call(self._save_run, sub_id, run)

    async def _save_run(self, sub_id: SourceId, run: SourceRun) -> None:
        (sub,) = [s for s, _ in await self._subscriptions() if s.id == sub_id]
        async with self._uow_factory() as uow:
            await uow.source_runs.save(sub, run)
            await uow.commit()

    # --- що лежить у базі -----------------------------------------------------------------

    def subscriptions(self) -> list[tuple[Subscription, bool]]:
        return self._portal.call(self._subscriptions)

    async def _subscriptions(self) -> list[tuple[Subscription, bool]]:
        companies = await self._rows(
            "SELECT id, user_id, platform, slug, name, enabled FROM source_companies "
            "ORDER BY created_at, id"
        )
        feeds = await self._rows(
            "SELECT id, user_id, source, query, enabled FROM source_feeds "
            "ORDER BY created_at, id"
        )
        return [
            (
                Subscription(
                    SourceId(id_), UserId(user), Platform(platform), slug, name
                ),
                enabled,
            )
            for id_, user, platform, slug, name, enabled in companies
        ] + [
            (
                Subscription(SourceId(id_), UserId(user), FeedSource(source), query),
                enabled,
            )
            for id_, user, source, query, enabled in feeds
        ]

    def has_source(self, sub_id: SourceId) -> bool:
        return self._portal.call(self.ahas_source, sub_id)

    async def ahas_source(self, sub_id: SourceId) -> bool:
        return any(s.id == sub_id for s, _ in await self._subscriptions())

    def enabled_of(self, sub_id: SourceId) -> bool:
        (enabled,) = [e for s, e in self.subscriptions() if s.id == sub_id]
        return enabled

    def delete(self, sub: Subscription) -> None:
        self._portal.call(self.adelete, sub)

    async def adelete(self, sub: Subscription) -> None:
        async with self._uow_factory() as uow:
            if isinstance(sub.kind, Platform):
                await uow.source_catalog.delete_company(sub.user_id, sub.id)
            else:
                await uow.source_catalog.delete_feed(sub.user_id, sub.id)
            await uow.commit()

    def run_of(self, sub: Subscription) -> SourceRun | None:
        return self._portal.call(self.arun_of, sub)

    async def arun_of(self, sub: Subscription) -> SourceRun | None:
        table, key = (
            ("source_company_runs", "company_id")
            if isinstance(sub.kind, Platform)
            else ("source_feed_runs", "feed_id")
        )
        rows = await self._rows(RUNS.format(table=table, key=key), id=sub.id.value)
        if not rows:
            return None
        ((ran_at, found, imported, filtered, duplicate, completed, error),) = rows
        assert isinstance(ran_at, datetime)
        return SourceRun(
            ran_at,
            ImportSummary(
                found=found,
                imported=imported,
                filtered=filtered,
                duplicate=duplicate,
                completed=completed,
            ),
            None if error is None else FailureReason(error),
        )

    def has_run(self, sub_id: SourceId) -> bool:
        """Є рядок стану прогону з цим id джерела (компанії чи стрічки)."""
        return self._portal.call(self.ahas_run, sub_id)

    async def ahas_run(self, sub_id: SourceId) -> bool:
        found = await self._rows(
            "SELECT 1 FROM source_company_runs WHERE company_id = :id "
            "UNION ALL SELECT 1 FROM source_feed_runs WHERE feed_id = :id",
            id=sub_id.value,
        )
        return bool(found)

    def run_count(self) -> int:
        return self._portal.call(self.arun_count)

    async def arun_count(self) -> int:
        ((companies,),) = await self._rows("SELECT count(*) FROM source_company_runs")
        ((feeds,),) = await self._rows("SELECT count(*) FROM source_feed_runs")
        return int(companies) + int(feeds)

    def job_count(self) -> int:
        return self._portal.call(self.ajob_count)

    async def ajob_count(self) -> int:
        ((count,),) = await self._rows("SELECT count(*) FROM jobs")
        return int(count)

    def refresh_requests(self) -> list[datetime | None]:
        """`handled_at` кожного запиту «оновити зараз»; None — запит чекає."""
        rows = self._portal.call(
            self._rows, "SELECT handled_at FROM source_refresh_requests ORDER BY id"
        )
        return [handled for (handled,) in rows]
