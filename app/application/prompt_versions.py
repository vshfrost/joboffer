"""Версія промптів запису: її визначає сервер із вмісту файлів промптів, а не агент."""

from dataclasses import dataclass

from application.ports.prompts import Prompts


@dataclass(frozen=True, slots=True)
class PromptVersions:
    """Версії промптів за видами записів. Змінився файл промпта виду — змінилась його версія."""

    analysis: str
    cv: str
    cover_letter: str


def prompt_versions(prompts: Prompts) -> PromptVersions:
    return PromptVersions("", "", "")
