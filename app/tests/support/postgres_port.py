"""Фіксований хостовий порт тестового Postgres (блок joboffer 18440–18459)."""

HOST = "127.0.0.1"
BASE_PORT = 18440
BLOCK_SIZE = 20


def postgres_host_binding(worker_id: str | None) -> tuple[str, int]:
    """Адреса публікації Postgres для воркера xdist (`gwN`; `master` або None — без xdist)."""
    return ("", 0)
