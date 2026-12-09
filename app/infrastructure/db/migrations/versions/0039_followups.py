"""Follow-up: канал користувача (Telegram-чат і перемикач), стан follow-up подачі й одноразові дії нагадувань.

Назад: усі три таблиці видаляються разом з даними.

Revision ID: 0039
Revises: 0038
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "followup_channels",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("telegram_chat_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "followup_enabled",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_followup_channels_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_followup_channels")),
    )
    op.create_table(
        "followup_states",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "reminders_sent", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("followed_up_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("snoozed_until", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "reminders_sent >= 0",
            name=op.f("ck_followup_states_reminders_sent_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["applications.job_id"],
            name=op.f("fk_followup_states_job_id_applications"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_followup_states_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("job_id", name=op.f("pk_followup_states")),
    )
    op.create_index(op.f("ix_followup_states_user_id"), "followup_states", ["user_id"])
    op.create_table(
        "followup_actions",
        sa.Column("action_id", sa.Text(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["applications.job_id"],
            name=op.f("fk_followup_actions_job_id_applications"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_followup_actions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("action_id", name=op.f("pk_followup_actions")),
    )
    op.create_index(
        op.f("ix_followup_actions_user_id"), "followup_actions", ["user_id"]
    )
    op.create_index(
        "uq_followup_actions_pending",
        "followup_actions",
        ["job_id"],
        unique=True,
        postgresql_where=sa.text("sent_at IS NULL AND used_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("followup_actions")
    op.drop_table("followup_states")
    op.drop_table("followup_channels")
