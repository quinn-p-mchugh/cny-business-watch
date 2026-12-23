"""Shared fixtures."""

from pathlib import Path

import pytest

from cbw.models import Entry, Report, Section
from cbw.parse import parse_pdf

ROOT = Path(__file__).resolve().parents[1]
NOV_2026_PDF = ROOT / "archive" / "2026-11-23.pdf"


@pytest.fixture(scope="session")
def nov2026() -> Report:
    """The November 2026 report, parsed once per test run."""
    return parse_pdf(NOV_2026_PDF)


def make_entry(key: str, text: str, section: Section = Section.EXPANSIONS, **kw) -> Entry:
    """Build a small entry for unit tests."""
    return Entry(key=key, business=kw.pop("business", key), section=section, text=text, **kw)


def make_report(report_id: str, entries: list[Entry]) -> Report:
    """Build a small report for unit tests."""
    return Report(
        report_id=report_id,
        report_date=report_id,
        report_month="Test 2026",
        pages=1,
        entries=entries,
    )
