"""Спільне для всіх наборів: один Postgres на процес (воркер xdist), а не на каталог тестів."""

from tests.support.postgres import database, database_url

__all__ = ["database", "database_url"]
