"""Прив'язка Telegram-чату: одноразовий код, його строк і стан каналу для користувача."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from domain.followups.followup import FollowupChannel
from domain.identity.ids import UserId

LINK_CODE_TTL = timedelta(minutes=15)


class TelegramStatus(StrEnum):
    NOT_CONNECTED = "not_connected"
    PENDING = "pending"
    CONNECTED = "connected"


@dataclass(frozen=True, slots=True)
class LinkCode:
    """Код прив'язки, як його знає сховище: чий, до коли живе, чи вже використано."""

    user_id: UserId
    expires_at: datetime
    used: bool

    def usable(self, now: datetime) -> bool:
        return False


def parse_username(value: str | None) -> str | None:
    return value


def telegram_status(
    channel: FollowupChannel, pending_until: datetime | None
) -> TelegramStatus:
    return TelegramStatus.NOT_CONNECTED
