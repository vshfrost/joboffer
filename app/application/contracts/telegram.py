"""Результати прив'язки Telegram: примітиви для HTTP."""

from dataclasses import dataclass
from datetime import datetime

from domain.followups.telegram import TelegramStatus


@dataclass(frozen=True, slots=True, kw_only=True)
class LinkCodeData:
    """Код видно лише тут, один раз: у сховищі лишається дайджест."""

    code: str
    url: str
    expires_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class TelegramStateData:
    status: TelegramStatus
    bot_configured: bool
    expires_at: datetime | None
    username: str | None
    followups_enabled: bool
