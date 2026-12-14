"""Вектори фактів після прогону: нові й змінені підтверджені є, видалені й непідтверджені — ні,
незмінені не рахуються повторно."""

import pytest
from anyio.from_thread import BlockingPortal
from sqlalchemy.ext.asyncio import AsyncEngine

from application.facts.embeddings import FactEmbeddingReport, FactEmbeddingUseCases
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.integration.fact_embeddings_support import Facts, refresh
from tests.integration.jobs_support import ALICE, BOB, uow
from tests.support.fake_embedder import FakeEmbedder

__all__ = ["uow"]


@pytest.fixture
def facts(portal: BlockingPortal, uow: UnitOfWorkFactory, engine: AsyncEngine) -> Facts:
    return Facts(portal, uow, engine)


def test_new_confirmed_fact_gets_a_vector(
    portal: BlockingPortal, uow: UnitOfWorkFactory, facts: Facts
) -> None:
    number = facts.add(ALICE, "Python")

    refresh(portal, uow, FakeEmbedder("model-a", offset=1.0))

    assert facts.vectors() == {(ALICE, number): ("model-a", "[6,1]")}


def test_facts_of_every_user_get_vectors(
    portal: BlockingPortal, uow: UnitOfWorkFactory, facts: Facts
) -> None:
    mine = facts.add(ALICE, "Python")
    theirs = facts.add(BOB, "Go")

    refresh(portal, uow, FakeEmbedder("model-a", offset=1.0))

    assert facts.vectors() == {
        (ALICE, mine): ("model-a", "[6,1]"),
        (BOB, theirs): ("model-a", "[2,1]"),
    }


def test_changed_fact_gets_a_new_vector_once_confirmed_again(
    portal: BlockingPortal, uow: UnitOfWorkFactory, facts: Facts
) -> None:
    number = facts.add(ALICE, "Python")
    refresh(portal, uow, FakeEmbedder("model-a", offset=1.0))

    facts.edit(ALICE, number, "Python and Postgres")
    facts.confirm(ALICE, number)
    refresh(portal, uow, FakeEmbedder("model-a", offset=1.0))

    assert facts.vectors() == {(ALICE, number): ("model-a", "[19,1]")}


def test_fact_with_the_same_words_in_other_case_is_embedded_again(
    portal: BlockingPortal, uow: UnitOfWorkFactory, facts: Facts
) -> None:
    number = facts.add(ALICE, "python")
    first = FakeEmbedder("model-a")
    refresh(portal, uow, first)

    facts.edit(ALICE, number, "PYTHON")
    facts.confirm(ALICE, number)
    second = FakeEmbedder("model-a")
    refresh(portal, uow, second)

    assert second.embedded == ["PYTHON"]


def test_unconfirmed_fact_has_no_vector(
    portal: BlockingPortal, uow: UnitOfWorkFactory, facts: Facts
) -> None:
    facts.add(ALICE, "Python", confirmed=False)

    refresh(portal, uow, FakeEmbedder("model-a"))

    assert facts.vectors() == {}


def test_fact_that_lost_confirmation_loses_its_vector(
    portal: BlockingPortal, uow: UnitOfWorkFactory, facts: Facts
) -> None:
    number = facts.add(ALICE, "Python")
    refresh(portal, uow, FakeEmbedder("model-a"))
    assert (ALICE, number) in facts.vectors()

    facts.edit(ALICE, number, "Python 3")
    refresh(portal, uow, FakeEmbedder("model-a"))

    assert facts.vectors() == {}


def test_deleted_fact_has_no_vector(
    portal: BlockingPortal, uow: UnitOfWorkFactory, facts: Facts
) -> None:
    gone = facts.add(ALICE, "Python")
    kept = facts.add(ALICE, "Go")
    refresh(portal, uow, FakeEmbedder("model-a", offset=1.0))

    facts.delete(ALICE, gone)
    refresh(portal, uow, FakeEmbedder("model-a", offset=1.0))

    assert facts.vectors() == {(ALICE, kept): ("model-a", "[2,1]")}


def test_second_run_does_not_embed_unchanged_facts(
    portal: BlockingPortal, uow: UnitOfWorkFactory, facts: Facts
) -> None:
    facts.add(ALICE, "Python")
    facts.add(ALICE, "Go")
    first = FakeEmbedder("model-a")
    refresh(portal, uow, first)
    assert first.embedded == ["Python", "Go"]

    second = FakeEmbedder("model-a")
    refresh(portal, uow, second)

    assert second.embedded == []


def test_report_counts_computed_unchanged_and_removed_facts(
    portal: BlockingPortal, uow: UnitOfWorkFactory, facts: Facts
) -> None:
    facts.add(ALICE, "Python")
    edited = facts.add(ALICE, "Go")
    refresh(portal, uow, FakeEmbedder("model-a"))
    facts.edit(ALICE, edited, "Rust")  # без підтвердження: вектор прибереться
    facts.add(ALICE, "Kotlin")

    report = portal.call(FactEmbeddingUseCases(uow, FakeEmbedder("model-a")).refresh)

    assert report == FactEmbeddingReport(
        model="model-a", confirmed=2, computed=1, unchanged=1, removed=1
    )


def test_only_the_new_fact_is_embedded_on_the_next_run(
    portal: BlockingPortal, uow: UnitOfWorkFactory, facts: Facts
) -> None:
    facts.add(ALICE, "Python")
    refresh(portal, uow, FakeEmbedder("model-a"))
    facts.add(ALICE, "Go")

    second = FakeEmbedder("model-a")
    refresh(portal, uow, second)

    assert second.embedded == ["Go"]
