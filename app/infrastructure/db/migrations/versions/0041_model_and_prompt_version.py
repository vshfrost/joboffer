"""Модель і версія промпта в аналізах і документах: дві необов'язкові колонки в кожній таблиці.

Старі записи лишаються з NULL (модель і версія невідомі). Назад: колонки зникають разом зі значеннями.

Revision ID: 0041
Revises: 0040
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0041"
down_revision: str | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("job_analyses", "documents")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("model", sa.Text(), nullable=True))
        op.add_column(table, sa.Column("prompt_version", sa.Text(), nullable=True))


def downgrade() -> None:
    for table in TABLES:
        op.drop_column(table, "prompt_version")
        op.drop_column(table, "model")
