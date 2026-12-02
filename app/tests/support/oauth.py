"""Підміна порту запитів на вхід OAuth для сценаріїв."""

from domain.oauth.entities import PendingAuthorization


class InMemoryPending:
    """Підміна порту `PendingAuthorizations` для core-тестів (без обмеження розміру)."""

    def __init__(self) -> None:
        self._items: dict[str, PendingAuthorization] = {}

    def put(self, rid: str, pending: PendingAuthorization) -> None:
        self._items[rid] = pending

    def get(self, rid: str) -> PendingAuthorization | None:
        return self._items.get(rid)

    def take(self, rid: str) -> PendingAuthorization | None:
        return self._items.pop(rid, None)
