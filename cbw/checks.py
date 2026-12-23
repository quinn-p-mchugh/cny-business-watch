"""Sanity checks that stop a badly parsed edition from being published.

DOL edits the report by hand. If a layout change breaks the parser, the
result is usually far fewer entries than normal, or many entries with no
business name. A figure or date that is not word for word in its
paragraph means the parser invented or garbled it. Editions that fail
these checks are still archived and saved as JSON, but they are left out
of reports, the site, and the newsletter, and the workflow opens an issue.
"""

from __future__ import annotations

from cbw.changes import largest_phrase
from cbw.dates import promises
from cbw.models import Edition, Entry, Section
from cbw.prose import display_name

MIN_ENTRIES = 30
"""Real editions have had about 100 entries. Far fewer means the parser broke."""

MAX_LOW_CONFIDENCE_SHARE = 0.10
"""At most this share of entries may lack a business name."""

REQUIRED_SECTIONS = (Section.EXPANSIONS, Section.LAYOFFS)
"""Sections every edition has had."""


def edition_problems(edition: Edition) -> list[str]:
    """List reasons an edition looks wrongly parsed.

    Args:
        edition: A parsed edition.

    Returns:
        Problems in plain words; empty if the edition looks fine.
    """
    problems: list[str] = []
    total = len(edition.entries)
    if total < MIN_ENTRIES:
        problems.append(f"Only {total} entries found (expected at least {MIN_ENTRIES}).")
    problems += [
        f"No entries in section {section.title!r}." for section in REQUIRED_SECTIONS if not edition.in_section(section)
    ]
    low = sum(1 for e in edition.entries if e.low_confidence)
    if total and low / total > MAX_LOW_CONFIDENCE_SHARE:
        problems.append(f"{low} of {total} entries have no business name.")
    problems += [
        f"{display_name(e.business)}: {phrase!r} is not in the report's words."
        for e in edition.entries
        for phrase in ungrounded(e)
    ]
    return problems


def ungrounded(entry: Entry) -> list[str]:
    """Figures and dates of an entry that are not word for word in its paragraph.

    Every figure the newsletter shows comes from these, so one missing from
    the paragraph means the parser invented or garbled it.

    Args:
        entry: A parsed entry.

    Returns:
        The phrases not found, ignoring case.
    """
    text = entry.text.lower().replace("’", "'")
    found = [f.phrase for f in entry.facts] + [entry.expected_when, entry.event_when]
    return [p for p in found if p and p.lower().replace("’", "'") not in text]


def review_notes(edition: Edition, draft: str) -> list[str]:
    """Lines of a draft to check by hand: a figure not in the report's words, or one picked from several.

    The parser never guesses silently: when a paragraph gives several
    promised dates or dollar figures, the draft shows one, and this says
    which and why so a person can confirm it.

    Args:
        edition: The edition the draft is for.
        draft: The draft's Markdown; only businesses it names are checked.

    Returns:
        One note per business to check.
    """
    notes = []
    shown = [e for e in edition.entries if any(m + display_name(e.business) in draft for m in ("**", "["))]
    for e in shown:
        reasons = [f"not in the report's words: {p!r}" for p in ungrounded(e)]
        dates = [when for _, when in promises(e.text)]
        if len(dates) > 1:
            reasons.append(f"date shown is {e.expected_when!r}, one of {len(dates)} the report gives")
        money = {f.phrase for f in e.facts_of("money")}
        if len(money) > 1:
            reasons.append(f"dollar figure shown is {largest_phrase(e, 'money')!r}, the largest of {len(money)}")
        if reasons:
            notes.append(f"Check {display_name(e.business)}: {'; '.join(reasons)}.")
    return notes
