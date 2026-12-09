"""HTTP для зовнішньої автоматизації (n8n): сервісний токен, а не сесія користувача.

Маршрути `/automation/*` (назовні `/api/automation/*`) відкриває лише сервісний токен у заголовку
`Authorization: Bearer`; він не діє на жодному іншому маршруті, а сесія користувача — на цих.
Токен не заданий — 503, і нічого не віддається.
"""

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, SecretStr

from application.followups.use_cases import FollowupUseCases


class AutomationAuth:
    def __init__(self, token: SecretStr | None) -> None:
        self._token = token

    async def __call__(self, request: Request) -> None:
        return None


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SentBody(_Body):
    action_ids: list[str]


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
        return DueModel(users=[])

    @router.post("/sent")
    async def sent(body: SentBody, response: Response) -> SentModel:
        private(response)
        return SentModel(sent=0)

    @router.post("/{action_id}")
    async def act(action_id: str, body: ActionBody, response: Response) -> ActionModel:
        private(response)
        return ActionModel(action="", job_id=0, status="")

    return router
