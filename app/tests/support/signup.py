"""Адаптери реєстрації для core-тестів: запити в пам'яті, unit of work з commit, версія умов, коди."""

from application.contracts.legal import LegalDoc, LegalDocument

TERMS_VERSION = "2026-10-28"


class FakeLegalDocuments:
    """Поточна версія умов — `version`; решта документів мають ту саму."""

    def __init__(self, version: str = TERMS_VERSION) -> None:
        self.version = version

    def get(self, doc: LegalDoc) -> LegalDocument:
        return LegalDocument(doc=doc, version=self.version, text=f"Текст {doc.value}")


class SequentialCodes:
    """`100001`, `100002`, … — шестицифрові, однаково в кожному прогоні."""

    def __init__(self) -> None:
        self._next = 100001

    def new(self) -> str:
        value = f"{self._next:06d}"
        self._next += 1
        return value
