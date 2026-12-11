"""Версія промптів запису: її визначає сервер із вмісту файлів промптів, а не агент."""

from dataclasses import dataclass
from hashlib import sha256

from application.ports.prompts import PromptKey, Prompts

# Файли, за якими агент пише запис: правила й описи тулів підготовки та збереження.
_ANALYSIS = (
    PromptKey.ANALYSIS_RUBRIC,
    PromptKey.MCP_TOOL_PREPARE_ANALYSIS,
    PromptKey.MCP_TOOL_SAVE_ANALYSIS,
)
_CV = (
    PromptKey.DOCUMENTS_CV_RULES,
    PromptKey.MCP_TOOL_PREPARE_CV,
    PromptKey.MCP_TOOL_SAVE_CV,
)
_COVER_LETTER = (
    PromptKey.DOCUMENTS_COVER_LETTER_RULES,
    PromptKey.MCP_TOOL_PREPARE_COVER_LETTER,
    PromptKey.MCP_TOOL_SAVE_COVER_LETTER,
)
_LENGTH = 12


@dataclass(frozen=True, slots=True)
class PromptVersions:
    """Версії промптів за видами записів. Змінився файл промпта виду — змінилась його версія."""

    analysis: str
    cv: str
    cover_letter: str


def prompt_versions(prompts: Prompts) -> PromptVersions:
    return PromptVersions(
        analysis=_version(prompts, _ANALYSIS),
        cv=_version(prompts, _CV),
        cover_letter=_version(prompts, _COVER_LETTER),
    )


def _version(prompts: Prompts, keys: tuple[PromptKey, ...]) -> str:
    """Перші 12 hex-знаків sha256 від імен і вмісту файлів; імʼя входить, щоб обмін текстів
    між файлами теж змінював версію."""
    digest = sha256()
    for key in keys:
        for part in (key.value, prompts.get(key)):
            data = part.encode("utf-8")
            digest.update(len(data).to_bytes(8, "big"))
            digest.update(data)
    return digest.hexdigest()[:_LENGTH]
