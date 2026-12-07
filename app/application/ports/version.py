"""Порт версії збірки: git-тег релізу, `git describe` між тегами або `unknown`."""

from typing import Protocol


class VersionSource(Protocol):
    def read(self) -> str: ...
