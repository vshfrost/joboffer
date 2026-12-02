"""Спільне для транспортних тестів: застосунок на справжньому Postgres, користувач із сесією, посів через use cases."""

import os
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx2
from fastapi.testclient import TestClient
from sqlalchemy import text

from application.contracts.actor import Actor, Channel, Scope
from application.contracts.analysis import AnalysisInput
from application.contracts.facts import FactInput
from application.contracts.identity import CreateUser
from application.contracts.kit import KitInput, KitQuestionInput, StoryInput
from application.contracts.prep import ResourceInput, StepInput, TopicInput
from application.contracts.quiz import QuestionInput
from application.mail.sync import MailSyncUseCases
from application.sources.imports import SourceImportUseCases
from bootstrap.api import container_of
from bootstrap.container import Container
from domain.documents.document import (
    Claim,
    Cv,
    CvEntry,
    CvSection,
    CvSectionName,
)
from domain.documents.ids import DocumentId
from domain.identity.ids import UserId
from domain.mail.mail import IncomingMail
from domain.sources.kinds import Platform
from domain.sources.posting import Posting
from infrastructure.db.unit_of_work import unit_of_work_factory
from infrastructure.http.auth import CSRF_HEADER
from infrastructure.pdf.files import FileDocuments
from infrastructure.system import RandomIds, SystemClock
from tests.support.images import FRAME, jpeg
from tests.support.mail import FakeMailbox, auth_headers

PASSWORD = "correct horse battery"
MAILBOX = "mailroom@example.com"
POSTING = "Senior Python engineer. Remote. Asyncio, Postgres."
CV = Cv(
    Claim("Senior Engineer", (1,)),
    Claim("Summary", (1,)),
    (CvSection(CvSectionName.SKILLS, (CvEntry(Claim("Python", (1,))),)),),
)


class User:
    """Користувач, що увійшов (cookie + CSRF), і засоби посіву даних, яких HTTP сам не створює."""

    def __init__(self, client: TestClient, email: str) -> None:
        self.client = client
        self.container: Container = container_of(client.app)  # type: ignore[arg-type]
        self.email = email
        self.user_id = self.call(
            self.container.identity.create_user,
            CreateUser(email=email, display_name="Користувач", password=PASSWORD),
        ).id
        login = client.post("/auth/login", json={"email": email, "password": PASSWORD})
        assert login.status_code == 200, login.text
        self.csrf = {CSRF_HEADER: str(login.json()["csrf_token"])}
        self.actor = Actor(
            user_id=UserId.parse(self.user_id),
            channel=Channel.CLI,
            client_id="test",
            grant_id=None,
            scopes=frozenset(Scope),
            correlation_id="test",
        )
        self.mailbox = FakeMailbox()

    def call[T](self, function: Callable[..., Awaitable[T]], *args: object) -> T:
        assert self.client.portal is not None
        return self.client.portal.call(partial(function, *args))

    # --- запити ----------------------------------------------------------------------------

    def send(self, method: str, path: str, **kwargs: Any) -> httpx2.Response:
        headers = {} if method in {"GET", "HEAD"} else self.csrf
        return self.client.request(method, path, headers=headers, **kwargs)

    # --- посів: усе, що в житті створюють HTTP або Claude -------------------------------------

    def job(self, title: str = "Backend", company: str = "Acme") -> int:
        posted = self.send(
            "POST",
            "/jobs",
            json={"text": f"{POSTING} {title}", "title": title, "company": company},
        )
        assert posted.status_code == 201, posted.text
        return int(posted.json()["job_id"])

    def application(self, job: int = 1) -> None:
        put = self.send(
            "PUT",
            f"/jobs/{job}/application",
            json={"channel": "email", "company_domains": ["acme.example"]},
        )
        assert put.status_code == 200, put.text

    def analysis(self, job: int = 1, *gaps: str) -> None:
        data = AnalysisInput(score=70, summary="Підсумок.", gaps=gaps)
        self.call(self.container.analysis.save_analysis, self.actor, job, data)

    def fact(self, *, confirm: bool = True) -> int:
        saved = self.call(
            self.container.facts.save_facts,
            self.actor,
            [FactInput(kind="skill", text="Python")],
        )
        number = saved.added[0].fact_number
        if confirm:
            self.call(self.container.facts.confirm_facts, self.actor, [number])
        return number

    def jpeg(self) -> tuple[bytes, str]:
        return jpeg(*FRAME), "image/jpeg"

    def documents_root(self) -> Path:
        return Path(os.environ["JOBOFFER_DOCUMENTS_DIR"]).parent

    def download_link(self, document: int = 1) -> str:
        return self.call(
            self.container.document_downloads.create_link, self.actor, document
        ).token

    def original_cv(self) -> None:
        self.call(self.container.facts.save_original_cv, self.actor, "Мій CV", "cv.txt")

    def photo(self) -> None:
        sent = self.client.post(
            "/photos",
            files={"file": ("me.jpg", *self.jpeg())},
            headers=self.csrf,
        )
        assert sent.status_code == 201, sent.text

    def document(self, job: int = 1) -> int:
        """Версія CV з PDF-файлом: у житті її кладе Claude через MCP."""

        async def run() -> int:
            async with self.container.engine.connect() as conn:
                row = await conn.execute(
                    text("SELECT id FROM users WHERE email = :email"),
                    {"email": self.email},
                )
                user = UserId(row.scalar_one())
            async with unit_of_work_factory(self.container.engine)() as tx:
                found = await tx.jobs.get(user, job)
                assert found is not None
                document = await tx.documents.add(
                    user,
                    DocumentId(uuid4()),
                    found.id,
                    CV,
                    datetime(2026, 3, 4, 5, 6, tzinfo=UTC),
                )
                await FileDocuments(self.documents_root() / "documents").write(
                    document.id, b"%PDF-1.7 sample"
                )
                await tx.commit()
                return document.number

        return self.call(run)

    def topic(self, job: int = 1) -> None:
        """Тема з планом із двох кроків і питанням квізу (крок 1, питання 1)."""
        self.analysis(job, "MySQL")
        item = TopicInput(
            slug="mysql", title="Тема mysql", kind="tech", gap="MySQL", summary="Про."
        )
        saved = self.call(self.container.prep.save_prep_topics, self.actor, job, [item])
        topic = saved[0].topic_number
        steps = [
            StepInput(
                kind="learn",
                title="Прочитати",
                minutes=60,
                resources=[ResourceInput(title="Доки", url="https://example.com/d")],
            ),
            StepInput(kind="practice", title="Написати", minutes=120),
            StepInput(kind="check", title="Відповісти", minutes=30),
        ]
        self.call(self.container.prep.save_topic_plan, self.actor, topic, steps)
        questions = [
            QuestionInput(question="Що таке індекс?", answer_points=["B-tree"])
        ]
        self.call(self.container.quiz.save_questions, self.actor, topic, questions)

    def interview_kit(self, job: int = 1) -> None:
        fact = self.fact()
        data = KitInput(
            questions=[
                KitQuestionInput(
                    kind="technical" if n % 2 else "behavioral",
                    question=f"Question {n}?",
                    topic_number=None,
                )
                for n in range(1, 6)
            ],
            stories=[
                StoryInput(
                    title=f"Story {n}",
                    situation="S",
                    task="T",
                    action="A",
                    result="R",
                    fact_ids=[fact],
                )
                for n in range(1, 4)
            ],
            company_questions=["Ask 1?", "Ask 2?", "Ask 3?"],
        )
        self.call(
            self.container.interview_kits.save_interview_kit, self.actor, job, data
        )

    def reply(self) -> int:
        """Лист компанії, що відповів на подачу (вакансія 1 уже з application): потрапляє в «Вхідні» й у відповіді."""
        address = str(self.client.get("/mail/settings").json()["address"])
        mail = IncomingMail(
            id="m1",
            received_at=datetime.now(UTC),
            from_address="hr@acme.example",
            from_name="HR",
            auth_headers=auth_headers("hr@acme.example", "none"),
            delivered_to=(address,),
            subject="Acme call",
            text="Could we schedule a call?",
        )
        sync = MailSyncUseCases(self.container.unit_of_work, SystemClock(), RandomIds())
        self.mailbox.deliver(mail)
        self.call(sync.sync_mail, self.mailbox, MAILBOX)
        return int(self.client.get("/mail").json()["items"][0]["id"])

    def filtered_job(self) -> None:
        """Вакансія з джерела, яку профіль уже не бере: її імпортували за порожнім профілем."""
        imports = SourceImportUseCases(
            self.container.unit_of_work, SystemClock(), RandomIds()
        )
        found = Posting(
            title="Product Manager",
            url="https://boards.example/pm",
            text="Description of Product Manager",
        )
        self.call(
            imports.import_postings,
            self.actor.user_id,
            Platform.GREENHOUSE,
            [found],
            "Acme",
        )
        rules = {"title_keywords": ["backend"], "title_exclude": [], "stop_words": []}
        self.send("PUT", "/profile/rules", json=rules)

    def company_source(self) -> str:
        added = self.send(
            "POST",
            "/sources/companies",
            json={"platform": "greenhouse", "slug": "acme"},
        )
        assert added.status_code == 201, added.text
        return str(added.json()["id"])

    def feed_source(self) -> str:
        added = self.send(
            "POST", "/sources/feeds", json={"source": "dou", "query": "category=python"}
        )
        assert added.status_code == 201, added.text
        return str(added.json()["id"])
