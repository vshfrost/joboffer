"""In-memory адаптери identity для core-тестів: та сама семантика, що в Postgres (унікальний email, commit)."""

import hashlib
import hmac

from domain.identity.password import PasswordHash


class FakePasswordHasher:
    """Швидкий хешер для core-тестів: сіль-лічильник + sha256. Не криптографія."""

    PREFIX = "fake"

    def __init__(self) -> None:
        self._counter = 0

    @staticmethod
    def _digest(salt: str, raw: str) -> str:
        return hashlib.sha256(f"{salt}:{raw}".encode()).hexdigest()

    async def hash(self, raw: str) -> PasswordHash:
        self._counter += 1
        salt = f"{self._counter:04d}"
        return PasswordHash(f"{self.PREFIX}${salt}${self._digest(salt, raw)}")

    async def verify(self, raw: str, stored: PasswordHash | None) -> bool:
        if stored is None:
            return False
        parts = stored.value.split("$")
        if len(parts) != 3 or parts[0] != self.PREFIX:
            return False
        return hmac.compare_digest(parts[2], self._digest(parts[1], raw))
