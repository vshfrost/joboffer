"""Фейки вихідної пошти для тестів: відправник, шаблони, аудит; журнал відправлень — справжній Postgres."""

from application.ports.templates import TemplateKey
from domain.mail.outgoing import MailUnavailable, OutgoingMail

SUBJECT = "Код підтвердження joboffer"
BODY = "Ваш код підтвердження: $code\n\nЯкщо це були не ви, просто проігноруйте лист.\n"
EXISTS_SUBJECT = "Акаунт joboffer уже існує"
EXISTS_BODY = "На цю адресу вже є акаунт joboffer. Просто увійдіть зі своїм паролем.\n"


class FakeSender:
    def __init__(self, *, error: MailUnavailable | None = None) -> None:
        self.sent: list[OutgoingMail] = []
        self.error = error

    async def send(self, mail: OutgoingMail) -> None:
        if self.error is not None:
            raise self.error
        self.sent.append(mail)


class FakeTemplates:
    def get(self, key: TemplateKey) -> str:
        return {
            TemplateKey.MAIL_SIGNUP_CODE: BODY,
            TemplateKey.MAIL_SIGNUP_CODE_SUBJECT: SUBJECT + "\n",
            TemplateKey.MAIL_ACCOUNT_EXISTS: EXISTS_BODY,
            TemplateKey.MAIL_ACCOUNT_EXISTS_SUBJECT: EXISTS_SUBJECT + "\n",
        }[key]


class FakeAudit:
    def __init__(self) -> None:
        self.events: list[str] = []

    def record(self, event: str) -> None:
        self.events.append(event)
