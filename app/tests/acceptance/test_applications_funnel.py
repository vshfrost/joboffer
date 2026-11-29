"""Кроки для features/applications_funnel.feature: воронка подач за версіями CV (чисте правило домену)."""

from datetime import UTC, date, datetime

import pytest
from pytest_bdd import given, parsers, scenarios, then

from domain.applications.application import (
    Application,
    ApplicationChannel,
    ApplicationStatus,
    CvVersion,
)
from domain.applications.funnel import FunnelRow, cv_funnel

scenarios("features/applications_funnel.feature")

DAY = date(2026, 1, 5)


@pytest.fixture
def applications() -> list[Application]:
    return []


def applied(status: str, cv: CvVersion | None, number: int) -> Application:
    return Application(
        job_number=number,
        status=ApplicationStatus(status),
        applied_on=DAY,
        channel=ApplicationChannel.EMAIL,
        ats=None,
        company_domains=(),
        company_emails=(),
        status_changed_at=datetime(2026, 1, 5, 9, 0, tzinfo=UTC),
        cv=cv,
    )


@given(parsers.parse('є подача з CV {version:d} у статусі "{status}"'))
def _with_cv(applications: list[Application], version: int, status: str) -> None:
    cv = CvVersion(number=version, saved_on=DAY, coverage_percent=80)
    applications.append(applied(status, cv, len(applications) + 1))


@given(parsers.parse('є подача без CV у статусі "{status}"'))
def _without_cv(applications: list[Application], status: str) -> None:
    applications.append(applied(status, None, len(applications) + 1))


def shown(row: FunnelRow) -> str:
    label = "невідомо" if row.cv is None else str(row.cv.number)
    return f"{label}:{row.applications}/{row.replies}/{row.interviews}"


@then(parsers.parse('воронка: "{expected}"'))
def _funnel(applications: list[Application], expected: str) -> None:
    rows = ";".join(shown(row) for row in cv_funnel(applications))
    assert (rows or "-") == expected
