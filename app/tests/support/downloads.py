"""Документи й токени для сценаріїв завантаження PDF: типові CV і лист, детерміновані токени."""

from domain.documents.document import (
    Claim,
    CoverLetter,
    Cv,
    CvEntry,
    CvSection,
    CvSectionName,
)

CV = Cv(
    Claim("Senior Engineer", (1,)),
    Claim("Summary", (1,)),
    (CvSection(CvSectionName.SKILLS, (CvEntry(Claim("Python", (1,))),)),),
)
LETTER = CoverLetter(("Dear team,", " ".join(["word"] * 150), "Best, Alex"), (1,))


class SequentialTokens:
    """Детерміновані «випадкові» токени: token-1, token-2, …"""

    def __init__(self) -> None:
        self._next = 1

    def new(self) -> str:
        token = f"token-{self._next}"
        self._next += 1
        return token
