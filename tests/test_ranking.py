"""Ordering lists so the biggest changes come first (`Ranker` in `cbw/newsletter/select.py`)."""

import pytest
from conftest import make_entry

from cbw.models import Fact
from cbw.newsletter.config import RankingSettings
from cbw.newsletter.select import Item, Ranker, change_share


def facts(new_jobs: int = 0, money: float = 0) -> list[Fact]:
    """New-jobs and dollar facts for a test entry."""
    found = [Fact("jobs_new", new_jobs, phrase=f"{new_jobs} new jobs")] if new_jobs else []
    return found + ([Fact("money", money, phrase=f"${money:,.0f}")] if money else [])


def test_a_small_opening_outranks_a_date_firming_up_at_a_giant():
    # December 14, 2026: Trader Joe's date went from "by the end of 2026" to
    # December 8 while Planet Fitness opened. The opening is the bigger news.
    giant_old = make_entry(
        "giant", "Giant will open in December 2026.", facts=facts(9000), expected_when="December 2026",
        expected_date="2026-12-31", stage="planned",
    )  # fmt: skip
    giant_new = make_entry(
        "giant", "Giant will open on December 8, 2026.", facts=facts(9000), expected_when="December 8, 2026",
        expected_date="2026-12-08", stage="planned",
    )  # fmt: skip
    gym_old = make_entry("gym", "Gym will open in October 2026.", facts=facts(40), stage="opening_soon")
    gym_new = make_entry("gym", "Gym opened on November 23, 2026.", facts=facts(40), stage="opened")
    ranker = Ranker(RankingSettings(), {"giant": giant_old, "gym": gym_old})
    items = [Item(giant_new, "updated"), Item(gym_new, "updated")]
    assert change_share(giant_old, giant_new, RankingSettings()) == 0.25
    assert [i.entry.key for i in sorted(items, key=lambda i: ranker.key(i, "jobs"))] == ["gym", "giant"]


def test_a_date_moved_a_year_or_more_counts_fully():
    # November 23, 2026: Micron's production start moved from 2027 to 2030.
    old = make_entry(
        "m", "Production will start in 2027.", expected_when="in 2027", expected_date="2027-12-31", stage="planned"
    )
    new = make_entry(
        "m", "Production will start in 2030.", expected_when="in 2030", expected_date="2030-12-31", stage="planned"
    )
    assert change_share(old, new, RankingSettings()) == 1.0
    assert change_share(old, new, RankingSettings(date_months=72)) == pytest.approx(0.5, abs=0.01)


def test_ties_go_to_more_jobs_then_dollars_not_report_order():
    plain = make_entry("plain", "Plain will add 70 new jobs.", facts=facts(70))
    funded = make_entry("funded", "Funded will add 70 new jobs.", facts=facts(70, money=160_000_000))
    ranker = Ranker()
    items = [Item(plain, "new"), Item(funded, "new")]
    assert [i.entry.key for i in sorted(items, key=lambda i: ranker.key(i, "new_jobs"))] == ["funded", "plain"]


def test_status_still_comes_first():
    small_new = make_entry("small", "Small will add 5 new jobs.", facts=facts(5))
    big_listed = make_entry("big", "Big will add 500 new jobs.", facts=facts(500))
    ranker = Ranker()
    items = [Item(big_listed, "listed"), Item(small_new, "new")]
    assert [i.entry.key for i in sorted(items, key=lambda i: ranker.key(i, "new_jobs"))] == ["small", "big"]
