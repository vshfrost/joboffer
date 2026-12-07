"""Адаптер порту `VersionSource`: файл `VERSION` з образу, інакше `git describe`, інакше `unknown`."""

import subprocess
from pathlib import Path

UNKNOWN = "unknown"
GIT_TIMEOUT_SECONDS = 5


class BuildVersion:
    """Читає версію один раз і запамʼятовує: агент не викликає git на кожен запит.

    Образ агента без .git, версію кладе в `VERSION` збірка (build-arg). Локально, з вихідників,
    файлу нема — версію дає `git describe` у теці файлу."""

    def __init__(self, file: Path) -> None:
        self._file = file
        self._version: str | None = None

    def read(self) -> str:
        if self._version is None:
            self._version = self._from_file() or self._from_git() or UNKNOWN
        return self._version

    def _from_file(self) -> str:
        try:
            return self._file.read_text(encoding="utf-8").strip()
        except OSError, UnicodeDecodeError:
            return ""

    def _from_git(self) -> str:
        try:
            done = subprocess.run(
                ["git", "describe", "--tags", "--always"],  # noqa: S607
                cwd=self._file.parent,
                capture_output=True,
                text=True,
                check=False,
                timeout=GIT_TIMEOUT_SECONDS,
            )
        except OSError, subprocess.SubprocessError:
            return ""
        return done.stdout.strip() if done.returncode == 0 else ""
