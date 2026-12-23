import json
from datetime import date
from pathlib import Path

import pytest

from cbw.dates import (
    DATE_PATTERN,
    date_mentions,
    is_stale,
    period_end,
    promised_date,
    split_sentences,
    stale_sentences,
)
from cbw.models import Report

AS_OF = date(2026, 11, 23)


@pytest.mark.parametrize(
    ("text", "end"),
    [
        ("June 22, 2026", date(2026, 6, 22)),
        ("March 2025", date(2025, 3, 31)),
        ("spring 2027", date(2027, 6, 20)),
        ("winter 2026", date(2027, 3, 20)),
        ("by 2025", date(2025, 12, 31)),
        ("by mid-2025", date(2025, 12, 31)),
    ],
)
def test_period_end(text, end):
    assert period_end(DATE_PATTERN.search(text)) == end


@pytest.mark.parametrize(
    ("sentence", "stale"),
    [
        ("The bank will open four branches by the end of 2025.", True),
        ("The store will open in spring 2027.", False),
        ("It was reported on September 16, 2021, that AMAZON will start hiring.", False),
        ("The store opened on June 20, 2026.", False),
        ("Work began in May 2024 and it is slated to open in fall 2026.", False),
        ("It plans to open before summer 2026.", True),
    ],
)
def test_is_stale(sentence, stale):
    assert is_stale(sentence, AS_OF) is stale


def test_split_sentences_keeps_initials():
    assert split_sentences("M. LEMP JEWELERS is closing. It opened in 1990.") == [
        "M. LEMP JEWELERS is closing.",
        "It opened in 1990.",
    ]


def test_stale_sentences_returns_only_overdue():
    text = "It will open by 2025. It will hire in spring 2027."
    assert stale_sentences(text, AS_OF) == ["It will open by 2025."]


def test_every_date_is_kept():
    """Micron's entry of December 14, 2026 gives 11 dates, counted by hand in its text; all are kept, in order.

    Before `dates`, only the promise picked for `expected_date` (in 2030) and
    the first month-and-year date (January 16, 2026) were stored. Six are
    promises, including "would be completed in 2041" and "By June 2027, ...
    will be on site", which the promise rule missed until "would" counted as
    future wording and a date opening the sentence could come before "will".
    """
    path = Path(__file__).resolve().parents[1] / "data" / "reports" / "2026-12-14.json"
    report = Report.from_dict(json.loads(path.read_text(encoding="utf-8")))
    micron = next(e for e in report.entries if e.key.startswith("MICRON"))
    found = [(m.kind, m.when) for m in date_mentions(micron.text)]
    assert found == [
        ("stated", "in 2023"),
        ("promise", "January 16, 2026"),
        ("promise", "in 2030"),
        ("promise", "in 2033"),
        ("promise", "in 2041"),
        ("stated", "April 2024"),
        ("stated", "In 2025"),
        ("stated", "June 2026"),
        ("stated", "July 2026"),
        ("promise", "October 21, 2026"),
        ("promise", "June 2027"),
    ]
    assert micron.dates == date_mentions(micron.text)


@pytest.mark.parametrize(
    ("sentence", "span"),
    [
        # Novanta, December 14, 2026: one layoff period, not two dates.
        (
            "Forty-nine workers will be impacted between March 31, 2027 and April 14, 2027.",
            ("2027-03-31", "2027-04-14"),
        ),
        # Syracuse Orthopedic Specialists, December 19, 2024: read as no date at all before.
        ("The layoffs will occur between March 9 and 23, 2025.", ("2025-03-09", "2025-03-23")),
    ],
)
def test_a_span_is_one_date(sentence, span):
    """ "Between ... and ..." is one span, which counts as missed only after its last day."""
    (mention,) = date_mentions(sentence)
    assert (mention.kind, mention.start, mention.date) == ("promise", *span)
    assert promised_date(sentence, date(2027, 4, 1)) == (mention.date, mention.when)
    assert not is_stale(sentence, date.fromisoformat(span[1]))


def test_a_passed_promise_is_the_first_sentences():
    """Oswego Health, December 14, 2026: the opening was missed, not the specialty hours added later."""
    text = (
        "OSWEGO HEALTH MEDICAL PRACTICE will open a primary care clinic on March 2, 2026, at 3448 State Route 31 "
        "in Baldwinsville (Onondaga County). In Summer 2026, the facility plans to add rotating specialty care hours."
    )
    assert promised_date(text, date(2026, 12, 14)) == ("2026-03-02", "March 2, 2026")
