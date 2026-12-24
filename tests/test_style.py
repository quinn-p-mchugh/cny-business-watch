"""House style in the published Markdown: capitals after a label's colon, and DOL's words in quote marks.

The pages are the committed output, which `tests/test_pipeline.py` checks the
pipeline still writes.
"""

import re

import pytest
from conftest import ROOT

from cbw.archive import archived_pdfs
from cbw.prose import quoted

NEWEST_DRAFT = ROOT / "newsletter" / f"{archived_pdfs(ROOT / 'archive')[-1].stem}.md"
"""The newsletter a run writes; drafts of earlier reports stay as they were sent."""

PUBLISHED = sorted(
    [
        NEWEST_DRAFT,
        *(ROOT / "site" / "reports").glob("*.md"),
        *(ROOT / "site" / "businesses").glob("*.md"),
        *(ROOT / "site" / "maintainers").glob("*.md"),
        *(ROOT / "tests" / "golden").glob("*.md"),
    ]
)
"""Markdown pages readers or maintainers see."""

LABEL_THEN_LOWERCASE = re.compile(r"(?:\*\*:|:\*\*) +[a-z]")
"""A bold label's colon, then a lowercase word: "**Status:** opened" or "**The Castle (Syracuse)**: last listed"."""

QUOTE_LINE = re.compile(r"^ *> (.*)")
"""A Markdown quote line; in these pages every one holds DOL's words."""


def test_there_are_pages_to_check():
    assert len(PUBLISHED) > 100


@pytest.mark.parametrize("path", PUBLISHED, ids=lambda p: str(p.relative_to(ROOT)))
def test_words_after_a_label_colon_start_with_a_capital(path):
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if LABEL_THEN_LOWERCASE.search(line)]
    assert lines == []


@pytest.mark.parametrize("path", PUBLISHED, ids=lambda p: str(p.relative_to(ROOT)))
def test_dol_quotes_are_in_quote_marks(path):
    quotes = [m[1] for line in path.read_text(encoding="utf-8").splitlines() if (m := QUOTE_LINE.match(line))]
    unmarked = [q for q in quotes if not re.fullmatch(r'"[^"]*"( \[Read the full entry on .*\]\(.*\))?', q)]
    assert unmarked == []


def test_a_quote_inside_dol_words_uses_single_marks():
    assert quoted('a "town center" with shops.') == "\"a 'town center' with shops.\""
