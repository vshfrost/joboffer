"""Результати контексту followups: примітиви для автоматизації."""

from dataclasses import dataclass

from domain.applications.application import ApplicationStatus
from domain.followups.followup import FollowupAction


@dataclass(frozen=True, slots=True, kw_only=True)
class DueItemData:
    action_id: str
    job_number: int
    title: str | None
    company: str | None
    days_since_applied: int
    job_url: str


@dataclass(frozen=True, slots=True, kw_only=True)
class DueUserData:
    """Нагадування одного користувача; користувач ідентифікується лише чатом."""

    chat_id: int
    items: tuple[DueItemData, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class FollowupActionData:
    action: FollowupAction
    job_number: int
    status: ApplicationStatus
