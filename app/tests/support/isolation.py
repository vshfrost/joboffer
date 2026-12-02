"""Ізоляція core-тестів: мережа й файлова система під час тесту заборонені.

Domain і application не мають IO, тож core-тест, що відкрив файл чи сокет, — це
дефект у тесті або в коді. Захист діє лише під час виконання тесту: збирання тестів
(імпорт модулів, читання .feature) іде до нього.
"""

import builtins
import io
import os
import socket
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest


class CoreIsolationError(AssertionError):
    """Core-тест спробував IO."""


# Дозволи, які вмикають fixtures бази: запуск контейнера (docker-py читає файли й сокет) і
# підключення до Postgres сценарію. Усе інше під час тесту заборонене.
_suspended = 0
_database: tuple[str, int] | None = None


@contextmanager
def io_allowed() -> Iterator[None]:
    """Тимчасово знімає заборону: лише для запуску Postgres у session-fixture."""
    global _suspended  # noqa: PLW0603
    _suspended += 1
    try:
        yield
    finally:
        _suspended -= 1


@contextmanager
def database_allowed(address: tuple[str, int]) -> Iterator[None]:
    """Дозволяє з'єднання лише з цією адресою (Postgres сценарію)."""
    global _database  # noqa: PLW0603
    _database = address
    try:
        yield
    finally:
        _database = None


def _deny(what: str, real: Callable[..., Any] | None = None) -> Callable[..., Any]:
    def blocked(*args: Any, **kwargs: Any) -> Any:
        if real is not None and _suspended:
            return real(*args, **kwargs)
        raise CoreIsolationError(f"core-тест не може використовувати {what}")

    return blocked


@contextmanager
def deny_io(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Забороняє файли й мережу; винятки — `io_allowed` і `database_allowed`."""
    real_connect = socket.socket.connect
    real_getaddrinfo = socket.getaddrinfo
    deny_connect = _deny("мережу (socket.connect)", real_connect)
    deny_dns = _deny("мережу (DNS)", real_getaddrinfo)

    def connect(sock: socket.socket, address: Any) -> Any:
        if _database is not None and address == _database:
            return real_connect(sock, address)
        return deny_connect(sock, address)

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if _database is not None and host == _database[0]:
            return real_getaddrinfo(host, *args, **kwargs)
        return deny_dns(host, *args, **kwargs)

    monkeypatch.setattr(
        builtins, "open", _deny("файлову систему (open)", builtins.open)
    )
    monkeypatch.setattr(io, "open", _deny("файлову систему (io.open)", io.open))
    monkeypatch.setattr(os, "open", _deny("файлову систему (os.open)", os.open))
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(
        socket,
        "create_connection",
        _deny("мережу", socket.create_connection),
    )
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    yield
