"""Збої моделі й зміна моделі: вектори перераховуються, збій не чіпає факти й не лишає напівзаписаного."""

import pytest
from anyio.from_thread import BlockingPortal
from sqlalchemy.ext.asyncio import AsyncEngine

from application.facts.embeddings import FactEmbeddingUseCases
from application.ports.embeddings import EmbeddingError
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.integration.fact_embeddings_support import Facts, refresh
from tests.integration.jobs_support import ALICE, uow
from tests.support.fake_embedder import FakeEmbedder

__all__ = ["uow"]


@pytest.fixture
def facts(portal: BlockingPortal, uow: UnitOfWorkFactory, engine: AsyncEngine) -> Facts:
    return Facts(portal, uow, engine)


def test_another_model_recomputes_every_vector(
    portal: BlockingPortal, uow: UnitOfWorkFactory, facts: Facts
) -> None:
    python = facts.add(ALICE, "Python")
    go = facts.add(ALICE, "Go")
    refresh(portal, uow, FakeEmbedder("model-a", offset=1.0))

    refresh(portal, uow, FakeEmbedder("model-b", offset=2.0))

    assert facts.vectors() == {
        (ALICE, python): ("model-b", "[6,2]"),
        (ALICE, go): ("model-b", "[2,2]"),
    }


def test_same_model_again_after_a_switch_back_is_recomputed(
    portal: BlockingPortal, uow: UnitOfWorkFactory, facts: Facts
) -> None:
    facts.add(ALICE, "Python")
    refresh(portal, uow, FakeEmbedder("model-a"))
    refresh(portal, uow, FakeEmbedder("model-b"))

    back = FakeEmbedder("model-a")
    refresh(portal, uow, back)

    assert back.embedded == ["Python"]


def test_model_failure_raises_and_leaves_facts_untouched(
    portal: BlockingPortal, uow: UnitOfWorkFactory, facts: Facts
) -> None:
    facts.add(ALICE, "Python")
    broken = FakeEmbedder("model-a")
    broken.fail_on = "Python"

    with pytest.raises(EmbeddingError):
        portal.call(FactEmbeddingUseCases(uow, broken).refresh)

    assert facts.vectors() == {}
    assert facts.add(ALICE, "Go") == 2


def test_failed_batch_keeps_vectors_of_earlier_batches_and_next_run_finishes(
    portal: BlockingPortal, uow: UnitOfWorkFactory, facts: Facts
) -> None:
    first = facts.add(ALICE, "Python")
    second = facts.add(ALICE, "Go")
    broken = FakeEmbedder("model-a", offset=1.0)
    broken.fail_on = "Go"

    with pytest.raises(EmbeddingError):
        portal.call(FactEmbeddingUseCases(uow, broken, batch_size=1).refresh)
    assert facts.vectors() == {(ALICE, first): ("model-a", "[6,1]")}

    healthy = FakeEmbedder("model-a", offset=1.0)
    refresh(portal, uow, healthy)

    assert healthy.embedded == ["Go"]
    assert facts.vectors() == {
        (ALICE, first): ("model-a", "[6,1]"),
        (ALICE, second): ("model-a", "[2,1]"),
    }
