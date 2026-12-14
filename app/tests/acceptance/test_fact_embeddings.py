"""Збій моделі ембедингів не заважає зберігати, змінювати, підтверджувати й видаляти факти."""

import pytest
from anyio.from_thread import BlockingPortal

from application.contracts.actor import Actor, Channel, Scope
from application.contracts.facts import FactInput
from application.facts.embeddings import FactEmbeddingUseCases
from application.facts.use_cases import FactUseCases
from application.ports.embeddings import EmbeddingError
from domain.identity.ids import UserId
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.support.clock import FakeClock
from tests.support.fake_embedder import FakeEmbedder
from tests.support.ids import SequentialIds
from tests.support.users import create_user


def test_facts_are_saved_confirmed_and_deleted_while_the_model_is_broken(
    portal: BlockingPortal,
    clock: FakeClock,
    ids: SequentialIds,
    uow_factory: UnitOfWorkFactory,
) -> None:
    user_id = UserId(ids.new())
    create_user(portal, uow_factory, user_id, "Alice", clock.now())
    actor = Actor(
        user_id=user_id,
        channel=Channel.WEB,
        client_id="web",
        grant_id=None,
        scopes=frozenset(Scope),
        correlation_id="test",
    )
    facts = FactUseCases(uow_factory, clock, ids)
    broken = FakeEmbedder()
    broken.fail_on = "Python"
    embeddings = FactEmbeddingUseCases(uow_factory, broken)

    portal.call(
        facts.save_facts,
        actor,
        [FactInput(kind="skill", text="Python"), FactInput(kind="skill", text="Go")],
    )
    portal.call(facts.confirm_facts, actor, [1, 2])
    with pytest.raises(EmbeddingError):
        portal.call(embeddings.refresh)
    portal.call(facts.save_facts, actor, [FactInput(kind="skill", text="Rust")])
    portal.call(facts.delete_fact, actor, 2)

    library = portal.call(facts.list_facts, actor)
    assert [(f.fact_number, f.text, f.confirmed) for f in library.facts] == [
        (1, "Python", True),
        (3, "Rust", False),
    ]
