"""Назва моделі, яку агент вказав у записі."""


def model_name(raw: str | None) -> str | None:
    """Назва без країв-пробілів; порожня чи не вказана — None."""
    if raw is None:
        return None
    return raw.strip() or None
