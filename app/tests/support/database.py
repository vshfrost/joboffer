"""Прямі запити до бази сценарію: лише щоб побачити, що саме лежить у сховищі (кількість, дайджести)."""

from typing import Any

from anyio.from_thread import BlockingPortal
from sqlalchemy import text

from infrastructure.db.unit_of_work import UnitOfWorkFactory


class Database:
    def __init__(self, portal: BlockingPortal, uow_factory: UnitOfWorkFactory) -> None:
        self._portal = portal
        self._uow_factory = uow_factory

    def rows(self, sql: str, **params: Any) -> list[tuple[Any, ...]]:
        async def run() -> list[tuple[Any, ...]]:
            async with self._uow_factory() as uow:
                result = await uow.session.execute(text(sql), params)
                return [tuple(row) for row in result]

        return self._portal.call(run)

    def scalar(self, sql: str, **params: Any) -> Any:
        ((value,),) = self.rows(sql, **params)
        return value

    def count(self, table: str) -> int:
        return int(self.scalar(f"SELECT count(*) FROM {table}"))  # noqa: S608

    def execute(self, sql: str, **params: Any) -> None:
        """Пряма зміна бази — лише для передумов, яких не дають use cases (скажімо, зникнення рядка)."""

        async def run() -> None:
            async with self._uow_factory() as uow:
                await uow.session.execute(text(sql), params)
                await uow.commit()

        self._portal.call(run)
