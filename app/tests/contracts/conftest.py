"""Contract-тести портів: один набір сценаріїв проганяється і на fakes, і на реальних адаптерах."""

from tests.support.core_conftest import portal
from tests.support.uow_fixtures import db, uow_factory

__all__ = ["db", "portal", "uow_factory"]
