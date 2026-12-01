"""Фіксований хостовий порт тестового Postgres (блок joboffer 18440–18459)."""

HOST = "127.0.0.1"
BASE_PORT = 18440
BLOCK_SIZE = 20


def postgres_host_binding(worker_id: str | None) -> tuple[str, int]:
    """Адреса публікації Postgres для воркера xdist (`gwN`; `master` або None — без xdist)."""
    number = 0 if worker_id in (None, "master") else int(worker_id.removeprefix("gw"))
    if number >= BLOCK_SIZE:
        msg = (
            f"воркер {worker_id}: тестовому Postgres joboffer відведено порти "
            f"{BASE_PORT}–{BASE_PORT + BLOCK_SIZE - 1}, воркерів може бути не більше {BLOCK_SIZE}"
        )
        raise ValueError(msg)
    return (HOST, BASE_PORT + number)
