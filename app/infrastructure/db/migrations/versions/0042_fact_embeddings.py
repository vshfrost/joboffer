"""Вектори підтверджених фактів: розширення `vector` і таблиця `fact_embeddings`.

Один вектор на факт: модель і відбиток тексту, з яких він порахований, лежать поруч — змінений факт чи
інша модель роблять вектор застарілим. Розмірність не зафіксована: різні моделі мають різну. Вектор
видаляється разом з фактом. Назад: таблиця зникає, розширення лишається (його могли ввімкнути й інші).

Revision ID: 0042
Revises: 0041
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0042"
down_revision: str | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


class _Vector(sa.types.UserDefinedType[str]):
    """Колонка `vector` без розмірності (pgvector); у міграції — лише для DDL."""

    cache_ok = True

    def get_col_spec(self, **_kw: object) -> str:
        return "vector"


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "fact_embeddings",
        sa.Column("fact_id", sa.Uuid(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("text_digest", sa.Text(), nullable=False),
        sa.Column("embedding", _Vector(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["fact_id"],
            ["facts.id"],
            name=op.f("fk_fact_embeddings_fact_id_facts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("fact_id", name=op.f("pk_fact_embeddings")),
    )


def downgrade() -> None:
    op.drop_table("fact_embeddings")
