"""Прив'язка Telegram: @username каналу, унікальний чат і одноразові коди `telegram_link_codes`.

Один чат належить одному користувачу (канали без чату не конфліктують). У `telegram_link_codes` — лише
sha256-дайджест коду. Назад: таблиця кодів, унікальність чату й колонка `telegram_username` зникають;
чат і перемикач follow-up лишаються.

Revision ID: 0040
Revises: 0039
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "followup_channels", sa.Column("telegram_username", sa.Text(), nullable=True)
    )
    op.create_unique_constraint(
        op.f("uq_followup_channels_telegram_chat_id"),
        "followup_channels",
        ["telegram_chat_id"],
    )
    op.create_table(
        "telegram_link_codes",
        sa.Column("code_digest", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_telegram_link_codes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("code_digest", name=op.f("pk_telegram_link_codes")),
    )
    op.create_index(
        op.f("ix_telegram_link_codes_user_id"), "telegram_link_codes", ["user_id"]
    )


def downgrade() -> None:
    op.drop_table("telegram_link_codes")
    op.drop_constraint(
        op.f("uq_followup_channels_telegram_chat_id"),
        "followup_channels",
        type_="unique",
    )
    op.drop_column("followup_channels", "telegram_username")
