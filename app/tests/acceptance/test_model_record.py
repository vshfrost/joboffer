"""Модель і версія промптів у записах: аналіз, CV і лист зберігають назву моделі, яку вказав агент, і версію
промптів, яку визначив сервер. Без назви моделі збереження проходить, а поле лишається порожнім."""

import pytest
from anyio.from_thread import BlockingPortal

from application.analysis.use_cases import AnalysisUseCases
from application.contracts.actor import Actor, Channel, Scope
from application.contracts.analysis import AnalysisInput
from application.contracts.documents import (
    ClaimData,
    CoverLetterData,
    CvData,
    CvEntryData,
    CvSectionData,
)
from application.contracts.jobs import JobInput
from application.contracts.profile import ContactsData
from application.documents.use_cases import DocumentUseCases
from application.jobs.use_cases import JobUseCases
from application.ports.prompts import PromptKey
from application.profile.use_cases import ProfileUseCases
from application.prompt_versions import PromptVersions
from domain.facts.fact import NewFact
from domain.facts.ids import FactId
from domain.identity.ids import UserId
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.pdf import Shop
from tests.support.users import create_user

VERSIONS = PromptVersions(
    analysis="aaaa00000001", cv="cccc00000002", cover_letter="llll00000003"
)


class FakePrompts:
    def get(self, key: PromptKey) -> str:
        return {
            PromptKey.ANALYSIS_RUBRIC: "Rubric for {candidate}{domain_examples}.",
            PromptKey.DOCUMENTS_CV_RULES: "CV rules.",
            PromptKey.DOCUMENTS_COVER_LETTER_RULES: "Letter rules.",
        }[key]


class World:
    def __init__(
        self,
        portal: BlockingPortal,
        clock: FakeClock,
        ids: SequentialIds,
        uow_factory: UnitOfWorkFactory,
    ) -> None:
        self.portal = portal
        user_id = UserId(ids.new())
        create_user(portal, uow_factory, user_id, "Alice", clock.now())
        self.actor = Actor(
            user_id=user_id,
            channel=Channel.WEB,
            client_id="web",
            grant_id=None,
            scopes=frozenset(Scope),
            correlation_id="test",
        )
        prompts = FakePrompts()
        self.analysis = AnalysisUseCases(uow_factory, clock, ids, prompts, VERSIONS)
        self.documents = DocumentUseCases(
            uow_factory, clock, ids, prompts, Shop().output(), VERSIONS
        )
        jobs = JobUseCases(uow_factory, clock, ids)
        profile = ProfileUseCases(uow_factory, clock)

        async def seed() -> None:
            await jobs.add_job(self.actor, JobInput(text="Job text", title="Dev"))
            await profile.save_section(self.actor, ContactsData(full_name="Alice A"))
            async with uow_factory() as uow:
                added = await uow.facts.add(
                    user_id,
                    FactId(ids.new()),
                    NewFact.parse(kind="experience", text="Built payment APIs"),
                    clock.now(),
                )
                await uow.facts.confirm(user_id, [added.number], clock.now())
                await uow.commit()

        portal.call(seed)


@pytest.fixture
def world(
    portal: BlockingPortal,
    clock: FakeClock,
    ids: SequentialIds,
    uow_factory: UnitOfWorkFactory,
) -> World:
    return World(portal, clock, ids, uow_factory)


def cv() -> CvData:
    facts = [1]
    entry = CvEntryData(
        heading=ClaimData(text="Engineer · Acme", fact_ids=facts),
        bullets=[ClaimData(text="Built service", fact_ids=facts)],
    )
    return CvData(
        headline=ClaimData(text="Senior Backend Engineer", fact_ids=facts),
        summary=ClaimData(text="Payments backend engineer", fact_ids=facts),
        sections=[CvSectionData(name="Experience", entries=[entry])],
    )


def letter() -> CoverLetterData:
    body = " ".join(["word"] * 150)
    return CoverLetterData(
        text=f"Dear team,\n\n{body}\n\nBest regards,\nAlex", fact_ids=[1]
    )


def analyse(world: World, model: str | None) -> None:
    data = AnalysisInput(score=70, summary="A role.", model=model)
    world.portal.call(world.analysis.save_analysis, world.actor, 1, data)


# --- аналіз ----------------------------------------------------------------------------------


def test_an_analysis_saved_with_a_model_shows_it_and_the_server_prompt_version(
    world: World,
) -> None:
    analyse(world, "claude-opus-5-5")
    read = world.portal.call(world.analysis.get_analysis, world.actor, 1)
    assert (read.model, read.prompt_version) == ("claude-opus-5-5", "aaaa00000001")


def test_an_analysis_saved_without_a_model_passes_and_the_model_is_empty(
    world: World,
) -> None:
    analyse(world, None)
    read = world.portal.call(world.analysis.get_analysis, world.actor, 1)
    assert read.model is None
    assert read.score == 70


def test_a_blank_model_name_counts_as_no_model(world: World) -> None:
    analyse(world, "   ")
    read = world.portal.call(world.analysis.get_analysis, world.actor, 1)
    assert read.model is None


def test_the_model_name_is_trimmed(world: World) -> None:
    analyse(world, "  claude-sonnet-5-5 ")
    read = world.portal.call(world.analysis.get_analysis, world.actor, 1)
    assert read.model == "claude-sonnet-5-5"


# --- CV і лист ------------------------------------------------------------------------------


def test_a_cv_saved_with_a_model_shows_it_and_the_cv_prompt_version(
    world: World,
) -> None:
    saved = world.portal.call(
        world.documents.save_cv, world.actor, 1, cv(), None, "claude-opus-5-5"
    )
    assert (saved.model, saved.prompt_version) == ("claude-opus-5-5", "cccc00000002")
    listed = world.portal.call(world.documents.list_documents, world.actor, 1)
    assert [(item.model, item.prompt_version) for item in listed] == [
        ("claude-opus-5-5", "cccc00000002")
    ]


def test_a_cv_saved_without_a_model_passes_and_the_model_is_empty(
    world: World,
) -> None:
    saved = world.portal.call(world.documents.save_cv, world.actor, 1, cv())
    assert saved.model is None
    assert saved.prompt_version == "cccc00000002"


def test_a_letter_saved_with_a_model_shows_it_and_the_letter_prompt_version(
    world: World,
) -> None:
    saved = world.portal.call(
        world.documents.save_cover_letter,
        world.actor,
        1,
        letter(),
        "claude-sonnet-5-5",
    )
    assert (saved.model, saved.prompt_version) == ("claude-sonnet-5-5", "llll00000003")


def test_a_letter_saved_without_a_model_passes_and_the_model_is_empty(
    world: World,
) -> None:
    saved = world.portal.call(
        world.documents.save_cover_letter, world.actor, 1, letter()
    )
    assert saved.model is None
