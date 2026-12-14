"""Міграція «модель і версія промпта»: нові колонки лише додаються, старі записи читаються без них."""

from datetime import UTC, datetime
from uuid import UUID

from anyio.from_thread import BlockingPortal
from sqlalchemy import text

from domain.identity.ids import UserId
from domain.jobs.ids import JobId
from infrastructure.db.engine import create_engine
from infrastructure.db.migrate import upgrade
from infrastructure.db.unit_of_work import unit_of_work_factory

BEFORE = "0040"
USER = UUID(int=0xF001)
JOB = UUID(int=0xF002)
NOW = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)
OLD_ROWS = (
    "INSERT INTO users (id, email, display_name, version, created_at) "
    "VALUES (:user, 'old@example.com', 'Old', 1, now())",
    "INSERT INTO jobs (id, user_id, job_number, text, created_at) "
    "VALUES (:job, :user, 1, 'job text', now())",
    "INSERT INTO job_analyses (id, user_id, job_id, score, work_mode, filters_passed, details, updated_at) "
    "VALUES (gen_random_uuid(), :user, :job, 61, NULL, true, "
    '\'{"summary": "Old analysis", "must_have": [], "nice_to_have": [], "keywords": [], '
    '"seniority": null, "location": "", "languages": [], "salary_min_eur": null, '
    '"salary_max_eur": null, "relocation": null, "reasons": [], "gaps": []}\', now())',
    "INSERT INTO documents (id, user_id, document_number, job_id, kind, version, content, created_at) "
    "VALUES (gen_random_uuid(), :user, 1, :job, 'cl', 1, "
    '\'{"paragraphs": ["' + " ".join(["word"] * 160) + '"], "fact_ids": [1]}\', now())',
)


async def old_database_after_migration(
    url: str,
) -> tuple[tuple[str | None, ...], tuple[str | None, ...], set[str]]:
    engine = create_engine(url)
    try:
        await upgrade(engine, BEFORE)
        async with engine.begin() as conn:
            for statement in OLD_ROWS:
                await conn.execute(text(statement), {"user": USER, "job": JOB})
        await upgrade(engine)
        factory = unit_of_work_factory(engine)
        async with factory() as tx:
            analysis = await tx.analyses.get(UserId(USER), JobId(JOB))
            document = await tx.documents.get(UserId(USER), 1)
        assert analysis is not None
        assert document is not None
        async with engine.connect() as conn:
            added = await conn.execute(
                text(
                    "SELECT table_name || '.' || column_name "
                    "FROM information_schema.columns "
                    "WHERE table_name IN ('job_analyses', 'documents') "
                    "AND column_name IN ('model', 'prompt_version')"
                )
            )
            columns = set(added.scalars())
        return (
            (str(analysis.analysis.score), analysis.model, analysis.prompt_version),
            (document.kind.value, document.model, document.prompt_version),
            columns,
        )
    finally:
        await engine.dispose()


def test_records_made_before_the_migration_are_read_without_model_and_version(
    portal: BlockingPortal, scratch_url: str
) -> None:
    analysis, document, columns = portal.call(old_database_after_migration, scratch_url)
    assert columns == {
        "job_analyses.model",
        "job_analyses.prompt_version",
        "documents.model",
        "documents.prompt_version",
    }
    assert analysis == ("61", None, None)
    assert document == ("cl", None, None)
