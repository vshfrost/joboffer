"""HTTP прив'язки Telegram: сторінка профілю (сесія + CSRF) і маршрут бота (сервісний токен).

Код прив'язки видає лише `POST /profile/telegram/link-code`, і лише в тій відповіді; стан коду код не
повертає. Бот (через n8n) приносить код і chat_id на `/automation/telegram/link`.
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from application.contracts.actor import Actor
from application.contracts.telegram import TelegramStateData
from application.followups.telegram import TelegramUseCases
from infrastructure.http.auth import HttpAuth
from infrastructure.http.automation import AutomationAuth

# Telegram ідентифікує чат знаковим 64-бітним числом; чат користувача з ботом — додатне.
MAX_CHAT_ID = 2**63 - 1


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FollowupsBody(_Body):
    enabled: bool


class LinkBody(_Body):
    code: str = Field(min_length=1)
    chat_id: int = Field(ge=1, le=MAX_CHAT_ID)
    username: str | None = None


class LinkCodeModel(BaseModel):
    code: str
    url: str
    expires_at: datetime


class TelegramModel(BaseModel):
    status: str
    bot_configured: bool
    expires_at: datetime | None
    username: str | None
    followups_enabled: bool


class LinkedModel(BaseModel):
    linked: bool


def _model(data: TelegramStateData) -> TelegramModel:
    return TelegramModel(
        status=data.status.value,
        bot_configured=data.bot_configured,
        expires_at=data.expires_at,
        username=data.username,
        followups_enabled=data.followups_enabled,
    )


def telegram_router(telegram: TelegramUseCases, auth: HttpAuth) -> APIRouter:
    router = APIRouter(prefix="/profile/telegram", tags=["profile"])
    Caller = Annotated[Actor, Depends(auth.actor)]

    def private(response: Response) -> None:
        response.headers["Cache-Control"] = "no-store"

    @router.get("")
    async def read(actor: Caller, response: Response) -> TelegramModel:
        private(response)
        return _model(await telegram.state(actor))

    @router.post("/link-code")
    async def link_code(actor: Caller, response: Response) -> LinkCodeModel:
        private(response)
        made = await telegram.create_link_code(actor)
        return LinkCodeModel(code=made.code, url=made.url, expires_at=made.expires_at)

    @router.delete("")
    async def disconnect(actor: Caller, response: Response) -> TelegramModel:
        private(response)
        return _model(await telegram.disconnect(actor))

    @router.put("/followups")
    async def set_followups(
        body: FollowupsBody, actor: Caller, response: Response
    ) -> TelegramModel:
        private(response)
        return _model(await telegram.set_followups(actor, body.enabled))

    return router


def telegram_automation_router(
    telegram: TelegramUseCases, auth: AutomationAuth
) -> APIRouter:
    router = APIRouter(
        prefix="/automation/telegram",
        tags=["automation"],
        dependencies=[Depends(auth)],
        include_in_schema=False,
    )

    @router.post("/link")
    async def link(body: LinkBody, response: Response) -> LinkedModel:
        response.headers["Cache-Control"] = "no-store"
        await telegram.link(body.code, body.chat_id, body.username)
        return LinkedModel(linked=True)

    return router
