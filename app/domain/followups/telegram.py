"""Прив'язка Telegram-чату: одноразовий код, його строк і стан каналу для користувача."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from domain.followups.followup import FollowupChannel
from domain.identity.ids import UserId
from domain.shared.errors import InvalidValue

LINK_CODE_TTL = timedelta(minutes=15)
_USERNAME = re.compile(r"[A-Za-z0-9_]{1,32}")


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
        """Не використаний і ще не прострочений: у момент закінчення код уже недійсний."""
        return not self.used and now < self.expires_at


def parse_username(value: str | None) -> str | None:
    """@username від бота: без пробілів і одного початкового «@»; порожнє — немає імені.
    `InvalidValue` (поле `username`) — не літери, цифри й підкреслення чи довше 32 символів."""
    if value is None:
        return None
    name = value.strip()
    if name == "":
        return None
    name = name.removeprefix("@")
    if _USERNAME.fullmatch(name) is None:
        raise InvalidValue(
            "username",
            "Імʼя користувача Telegram — до 32 літер, цифр і підкреслень.",
        )
    return name


def telegram_status(
    channel: FollowupChannel, pending_until: datetime | None
) -> TelegramStatus:
    """Чат є — підключено (перемикач follow-up цього не змінює); інакше чекаємо, поки живий код."""
    if channel.chat_id is not None:
        return TelegramStatus.CONNECTED
    if pending_until is not None:
        return TelegramStatus.PENDING
    return TelegramStatus.NOT_CONNECTED
