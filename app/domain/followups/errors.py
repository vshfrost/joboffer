"""Помилки follow-up: стабільні коди для мапінгу назовні; повідомлення українською."""

from domain.shared.errors import Conflict, DomainError


class ActionAlreadyUsed(Conflict):
    """З цим `action_id` дію вже виконано: одноразовий ідентифікатор удруге не діє."""

    code = "action_used"


class ActionAlreadySent(Conflict):
    """Для цього `action_id` нагадування вже позначено надісланим: лічильник удруге не росте."""

    code = "action_sent"


class TransitionNotAllowed(Conflict):
    """Подача не може перейти в запитаний статус (чинні `TRANSITIONS`)."""

    code = "transition_not_allowed"


class AutomationDisabled(DomainError):
    """Сервісний токен автоматизації не задано: `/automation/*` нічого не віддає. HTTP 503 дає транспорт."""

    code = "automation_disabled"
