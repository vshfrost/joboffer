"""Фейкова скринька застосунку для тестів пошти: Gmail — зовнішній сервіс, сховище — справжній Postgres."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from domain.identity.ids import UserId
from domain.mail.mail import CursorExpired, IncomingMail, MailboxError, MailChanges
from domain.mail.sender_auth import AuthHeaders


def auth_headers(from_address: str, dmarc: str = "pass") -> AuthHeaders:
    """Верхній Authentication-Results скриньки застосунку з вердиктом DMARC для домену From."""
    domain = from_address.rpartition("@")[2]
    return (
        (
            "authentication-results",
            f"mx.google.com; dmarc={dmarc} (p=NONE sp=NONE dis=NONE) header.from={domain}",
        ),
    )


@dataclass
class FakeMailbox:
    """Скринька застосунку в пам'яті: курсор — лічильник, кожен новий лист його збільшує."""

    cursor: int = 100
    mails: dict[str, IncomingMail] = field(default_factory=dict)
    # (курсор після листа, id листа)
    history: list[tuple[int, str]] = field(default_factory=list)
    # Курсори, менші за цей, протухли.
    expired_before: int = 0
    # Листи, що є в змінах, але зникли до читання.
    gone: set[str] = field(default_factory=set)
    # Якщо задано — кожен виклик падає з цією помилкою.
    error: MailboxError | None = None
    since_calls: list[datetime] = field(default_factory=list)
    fetched: list[str] = field(default_factory=list)

    def deliver(self, *mails: IncomingMail) -> None:
        for mail in mails:
            self.cursor += 1
            self.mails[mail.id] = mail
            self.history.append((self.cursor, mail.id))

    async def profile_cursor(self) -> str:
        self._check()
        return str(self.cursor)

    async def changes(self, cursor: str) -> MailChanges:
        self._check()
        if int(cursor) < self.expired_before:
            raise CursorExpired("протух")
        ids = tuple(gmail_id for at, gmail_id in self.history if at > int(cursor))
        return MailChanges(ids, str(self.cursor))

    async def since(self, moment: datetime) -> list[str]:
        self._check()
        self.since_calls.append(moment)
        return [m.id for m in self.mails.values() if m.received_at > moment]

    async def message(self, message_id: str) -> IncomingMail | None:
        self._check()
        self.fetched.append(message_id)
        return None if message_id in self.gone else self.mails.get(message_id)

    def _check(self) -> None:
        if self.error is not None:
            raise self.error


def user(number: int) -> UserId:
    return UserId(UUID(int=number))
