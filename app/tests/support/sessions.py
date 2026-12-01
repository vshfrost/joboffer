"""Детерміновані токени сесій для сценаріїв."""


class SequentialTokens:
    """`token-1`, `token-2`, … — однаково в кожному прогоні."""

    def __init__(self) -> None:
        self._next = 1

    def new(self) -> str:
        value = f"token-{self._next}"
        self._next += 1
        return value
