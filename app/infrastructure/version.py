"""Адаптер порту `VersionSource`: файл `VERSION` з образу, інакше `git describe`, інакше `unknown`."""

from pathlib import Path


class BuildVersion:
    def __init__(self, file: Path) -> None:
        self._file = file

    def read(self) -> str:
        return ""
