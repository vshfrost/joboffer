"""ORM-таблиці контексту followups. Назовні адаптера не виходять: лише через repository."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.base import Base


class FollowupChannelRow(Base):
    """Куди слати нагадування користувачу: Telegram-чат (NULL — не підключено) і перемикач follow-up.
    Без рядка — канал не підключено."""

    __tablename__ = "followup_channels"

    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # Один чат — один користувач; NULL-ів (канал без чату) може бути скільки завгодно.
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    telegram_username: Mapped[str | None] = mapped_column(Text)
    followup_enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class TelegramLinkCodeRow(Base):
    """Код прив'язки Telegram: лише sha256-дайджест, власник, строк і ознака використання."""

    __tablename__ = "telegram_link_codes"

    code_digest: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FollowupStateRow(Base):
    """Стан follow-up подачі: скільки нагадувань надіслано, коли останнє, від якого моменту
    відлік 7 днів («написав follow-up») і до якого моменту відкладено. Без рядка — нуль нагадувань."""

    __tablename__ = "followup_states"
    __table_args__ = (
        CheckConstraint("reminders_sent >= 0", name="reminders_sent_valid"),
    )

    job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("applications.job_id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    reminders_sent: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    followed_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FollowupActionRow(Base):
    """Одноразовий `action_id` нагадування. Один «живий» (не надісланий і не використаний) на подачу."""

    __tablename__ = "followup_actions"
    __table_args__ = (
        Index(
            "uq_followup_actions_pending",
            "job_id",
            unique=True,
            postgresql_where=text("sent_at IS NULL AND used_at IS NULL"),
        ),
    )

    action_id: Mapped[str] = mapped_column(Text, primary_key=True)
    job_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("applications.job_id", ondelete="CASCADE")
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
