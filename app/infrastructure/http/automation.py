"""HTTP для зовнішньої автоматизації (n8n): сервісний токен, а не сесія користувача.

Маршрути `/automation/*` (назовні `/api/automation/*`) відкриває лише сервісний токен у заголовку
`Authorization: Bearer`; він не діє на жодному іншому маршруті, а сесія користувача — на цих.
Токен не заданий — 503, і нічого не віддається.
"""

import hmac

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from application.followups.use_cases import FollowupUseCases
from domain.followups.errors import AutomationDisabled
from domain.identity.errors import NotAuthenticated

MAX_SENT_BATCH = 500


class AutomationAuth:
    def __init__(self, token: SecretStr | None) -> None:
        self._token = token

    async def __call__(self, request: Request) -> None:
        """Токен не заданий — 503 для будь-якого запиту; інакше потрібен точний Bearer, інакше 401.
        Порівняння сталого часу, щоб відповідь не підказувала, скільки символів збіглося."""
        if self._token is None:
            raise AutomationDisabled("Автоматизацію не налаштовано.")
        scheme, _, supplied = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer":
            supplied = ""
        if not hmac.compare_digest(
            supplied.encode(), self._token.get_secret_value().encode()
        ):
            raise NotAuthenticated("Потрібен сервісний токен.")


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SentBody(_Body):
    action_ids: list[str] = Field(max_length=MAX_SENT_BATCH)


class ActionBody(_Body):
    action: str


class DueItemModel(BaseModel):
    action_id: str
    job_id: int
    title: str | None
    company: str | None
    days_since_applied: int
    job_url: str


class DueUserModel(BaseModel):
    chat_id: int
    items: list[DueItemModel]


class DueModel(BaseModel):
    users: list[DueUserModel]


class SentModel(BaseModel):
    sent: int


class ActionModel(BaseModel):
    action: str
    job_id: int
    status: str


def automation_router(followups: FollowupUseCases, auth: AutomationAuth) -> APIRouter:
    router = APIRouter(
        prefix="/automation/followups",
        tags=["automation"],
        dependencies=[Depends(auth)],
        include_in_schema=False,
    )

    def private(response: Response) -> None:
        response.headers["Cache-Control"] = "no-store"

    @router.get("/due")
    async def due(response: Response) -> DueModel:
        private(response)
        return DueModel(
            users=[
                DueUserModel(
                    chat_id=group.chat_id,
                    items=[
                        DueItemModel(
                            action_id=item.action_id,
                            job_id=item.job_number,
                            title=item.title,
                            company=item.company,
                            days_since_applied=item.days_since_applied,
                            job_url=item.job_url,
                        )
                        for item in group.items
                    ],
                )
                for group in await followups.due()
            ]
        )

    @router.post("/sent")
    async def sent(body: SentBody, response: Response) -> SentModel:
        private(response)
        await followups.mark_sent(body.action_ids)
        return SentModel(sent=len(body.action_ids))

    @router.post("/{action_id}")
    async def act(action_id: str, body: ActionBody, response: Response) -> ActionModel:
        private(response)
        done = await followups.act(action_id, body.action)
        return ActionModel(
            action=done.action.value,
            job_id=done.job_number,
            status=done.status.value,
        )

    return router
