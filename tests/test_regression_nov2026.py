"""Regression tests against the November 2026 edition (archive/2026-11-23.pdf).

Expected values were counted by hand from the PDF on 2026-11-28.
Workers affected rose from 528 to 538 when number classification moved to
spaCy, which reads ZERRILLO GARDENS' "operates with 10 staff members".
"""

import json

import pytest
from conftest import ROOT

from cbw.models import Edition, Section
from cbw.stats import edition_stats


def test_header(nov2026):
    assert nov2026.edition_date == "2026-11-23"
    assert nov2026.edition_month == "November 2026"
    assert nov2026.pages == 12
    assert nov2026.warnings == []


def test_section_counts(nov2026):
    stats = edition_stats(nov2026)
    assert stats.count(Section.EXPANSIONS) == 83
    assert stats.count(Section.LAYOFFS) == 21
    assert nov2026.labor_disputes_note == "None to report."


def test_layoff_totals(nov2026):
    stats = edition_stats(nov2026)
    assert stats.layoff_workers_stated == 538
    assert stats.layoff_entries_with_number == 12
    assert stats.warn_notices == 6


def test_entries_split_across_columns_are_joined(nov2026):
    by_key = nov2026.by_key()
    assert "Cortlandville Planning Board" in by_key["BYRNE DAIRY"].text
    assert "Salt City Constructors" in by_key["INTERSTATE 81"].text
    assert "first two fabrication plants" in by_key["MICRON TECHNOLOGY INC"].text


def test_page_numbers_do_not_leak_into_text(nov2026):
    by_key = nov2026.by_key()
    assert by_key["FELIX SCHOELLER NORTH AMERICA"].county == "Oswego"
    assert by_key["SPAGHETTI WAREHOUSE"].county == "Onondaga"
    assert by_key["CAYUGA MILK INGREDIENTS"].text.endswith("shelf life.")


def test_entries_after_page_breaks_are_separate(nov2026):
    keys = set(nov2026.by_key())
    assert {"ANHEUSER BUSCH", "CHARCOAL GRILL & MODERN BUFFET", "VILLAGE BAGEL CO"} <= keys


def test_no_low_confidence_entries(nov2026):
    assert [e.key for e in nov2026.entries if e.low_confidence] == []


def test_unions(nov2026):
    by_key = nov2026.by_key()
    assert by_key["OSWEGO BEVERAGE COMPANY"].union == "Teamsters Local 1149"
    assert by_key["PIEDMONT AIRLINES"].union.startswith("Communications Workers of America")


def test_towns_addresses_and_categories(nov2026):
    by_key = nov2026.by_key()
    zerrillo = by_key["ZERRILLO GARDENS"]
    assert (zerrillo.town, zerrillo.workers_affected, zerrillo.category) == ("East Syracuse", 10, "Agriculture")
    assert by_key["AMERICAN FREIGHT FURNITURE AND MATTRESS"].addresses == ["4124 NYS 31", "2410 Erie Blvd. East"]
    assert by_key["BURLINGTON STORES INC"].addresses == ["5671 Circle Drive East"]
    # A job fair's place is not the business's: Embassy Suites for Micron, CNY Works for I-81 (checked in the PDF).
    assert by_key["MICRON TECHNOLOGY INC"].addresses == []
    assert by_key["INTERSTATE 81"].addresses == ["515 Oakwood Avenue", "217 Montgomery Street"]
    assert by_key["7 BREW"].town == "Oswego"
    assert by_key["7 BREW"].category == "Food and drink"
    assert sum(1 for e in nov2026.entries if e.town) >= 90


def test_jobs_facts(nov2026):
    by_key = nov2026.by_key()
    assert [(f.kind, f.value) for f in by_key["BYRNE DAIRY"].facts_of("jobs_new")] == [("jobs_new", 224)]
    assert by_key["MARQUARDT SWITCHES"].facts_of("jobs_retained")[0].value == 60
    # Checked against the PDF: "9,000 direct jobs and an additional 40,000 spin-off jobs".
    from cbw.changes import largest_phrase

    micron = by_key["MICRON TECHNOLOGY INC"]
    assert largest_phrase(micron, "jobs_new") == "9,000 direct jobs"
    assert [f.value for f in micron.facts_of("jobs")] == [40_000]
    unclassified = [f for e in nov2026.entries for f in e.facts_of("other")]
    assert len(unclassified) <= 3


def test_promised_date_is_the_next_milestone(nov2026):
    # Checked against the PDF: each paragraph gives an earlier date that has passed.
    by_key = nov2026.by_key()
    assert by_key["HIDDEN LEVEL INC"].expected_when == "November 2026"  # not "begin in March 2025"
    assert by_key["MICRON TECHNOLOGY INC"].expected_when == "in 2030"  # initial production, not January 16, 2026
    assert by_key["NEW YORK BUS SALES"].expected_when == "September 2025"  # the move, not August 2024
    assert by_key["TEMPO BY HILTON"].expected_when == "spring 2026"  # construction, not "later in 2025"


def test_money_says_what_kind_it_is(nov2026):
    from cbw.changes import largest_phrase

    by_key = nov2026.by_key()
    assert largest_phrase(by_key["WHITE PINE SCIENCE & TECHNOLOGY PARK"], "money") == "$15,000 contract"
    assert largest_phrase(by_key["NEW YORK BUS SALES"], "money") == "$820,000 in tax breaks"
    assert largest_phrase(by_key["SAAB"], "money") == "$51 million U.S. Navy radar contract"
    assert largest_phrase(by_key["ANHEUSER BUSCH"], "money") == "$13 million investment"
    assert largest_phrase(by_key["AQUARIUM"], "money") == "$85 million"  # not the business's own name in capitals


def test_job_count_reaches_its_noun(nov2026):
    entry = nov2026.by_key()["THE CASTLE"]
    assert [f.phrase for f in entry.facts_of("jobs_new")] == [
        "13 full-time and 29 part-time workers",
        "29 part-time workers",
    ]
    assert [f.value for f in entry.facts_of("jobs_new")] == [13, 29]  # both count toward totals
    assert [f.phrase for f in entry.shown_facts("jobs_new")] == ["13 full-time and 29 part-time workers"]


@pytest.mark.parametrize("path", sorted((ROOT / "data" / "editions").glob("*.json")), ids=lambda p: p.stem)
def test_every_figure_and_date_is_in_the_reports_words(path):
    # Holds for every archived edition, so a new report's edge cases are caught without a rule per case.
    from cbw.checks import ungrounded

    edition = Edition.from_dict(json.loads(path.read_text(encoding="utf-8")))
    assert {e.key: ungrounded(e) for e in edition.entries if ungrounded(e)} == {}


def test_review_notes_name_what_was_picked(nov2026):
    from cbw.checks import review_notes

    notes = review_notes(nov2026, "**Fairfield Inn & Suites (Clay)**, **Trader Joe's (Camillus)**")
    assert notes == ["Check Fairfield Inn & Suites: dollar figure shown is '$24.1 million project', the largest of 2."]


def test_unrecognized_numbers_are_bold_in_the_quote(nov2026):
    from cbw.report import section_unclassified

    text = "\n".join(section_unclassified(nov2026))
    assert "- **Onondaga Community College (Syracuse)**\n\n  > The college is recruiting" in text
    assert "spring semester in **26 of its departments**." in text
