"""Pick each audience's entries and format them as list lines and model data."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta

from cbw.changes import DONE_STAGES, Delta, deltas, previous_promise
from cbw.compare import Comparison
from cbw.dates import DATE_PATTERN, period_end, split_sentences
from cbw.events import stage_label
from cbw.knowledge import Track
from cbw.models import Entry
from cbw.newsletter.config import Audience, RankingSettings, Settings

STATUS_ORDER = {"new": 0, "updated": 1, "listed": 2}
CONTEXT_CHARS = 240
"""The context sentence under a list line is cut to about this length."""

SUMMARY_CHARS = 450
"""Entry text sent to the model is cut to this length."""


@dataclass(frozen=True)
class Item:
    """One entry chosen for an audience.

    Attributes:
        entry: The entry.
        status: "new", "updated", or "listed".
        track: The business's history, if known.
        url: Its business page on the site, or "".
    """

    entry: Entry
    status: str
    track: Track | None = None
    url: str = ""

    @property
    def since(self) -> str:
        """For an unchanged business, the date (ISO) of the report it has been unchanged since; else "".

        See `Track.unchanged_since`.
        """
        return self.track.unchanged_since if self.status == "listed" and self.track else ""

    @property
    def since_order(self) -> int:
        """A sort key that puts the most recently changed of the unchanged businesses first; 0 for others."""
        return -int(self.since.replace("-", "")) if self.since else 0


def entry_status(entry: Entry, comparison: Comparison) -> str:
    """Say whether an entry is new, changed, or unchanged since the last report.

    Args:
        entry: An entry in the current report.
        comparison: The current report's comparison.

    Returns:
        "new", "updated" (a fact changed; see `Comparison.updated`) or
        "listed". Every entry of a first (baseline)
        report is "listed", since nothing is known about what came before.
    """
    if comparison.baseline:
        return "listed"
    if entry.key in comparison.added:
        return "new"
    return "updated" if entry.key in comparison.updated else "listed"


def rank_value(entry: Entry, rank_by: str) -> float:
    """The size an audience's entries are ordered by.

    Args:
        entry: An entry.
        rank_by: "jobs" (any jobs figure), "new_jobs", "money", or "workers_affected".

    Returns:
        The largest matching figure, or 0.
    """
    if rank_by == "workers_affected" and entry.workers_affected:
        return entry.workers_affected
    kinds = {"money": ("money",), "new_jobs": ("jobs_new",)}.get(
        rank_by, ("jobs_new", "jobs_lost", "jobs_existing", "jobs_retained", "jobs")
    )
    values = [f.value_max or f.value or 0 for f in entry.facts_of(*kinds)]
    return max(values, default=0)


def _months_moved(old: Entry, new: Entry) -> float | None:
    """How far a promised date moved, in months, either way.

    Args:
        old: The entry in the previous report.
        new: The entry in this report.

    Returns:
        The months, or None when either date can't be read.
    """
    try:
        was, now = date.fromisoformat(previous_promise(old, new)[0]), date.fromisoformat(new.expected_date or "")
    except ValueError:
        return None
    return abs((now - was).days) / (365.25 / 12)


def _figure_share(was: float, now: float) -> float:
    """How much a figure moved, as a share of the larger value.

    Args:
        was: The old figure.
        now: The new figure.

    Returns:
        From 0 to 1; 100 to 70 gives 0.3, none to 50 gives 1.

    Examples:
        >>> _figure_share(100, 70)
        0.3
    """
    return abs(now - was) / max(was, now, 1)


def delta_share(delta: Delta, old: Entry, new: Entry, weights: RankingSettings) -> float:
    """The share of a business one change touches, from `[ranking]` in newsletter.toml.

    Args:
        delta: One field that changed.
        old: The entry in the previous report.
        new: The entry in this report.
        weights: The ranking settings.

    Returns:
        From 0 to 1.
    """
    if delta.field == "stage":
        return weights.done if new.stage in DONE_STAGES else weights.stage
    if delta.field == "date":
        months = _months_moved(old, new)
        return weights.floor if months is None else min(months / weights.date_months, 1.0)
    if delta.field == "jobs":
        return _figure_share(rank_value(old, "new_jobs"), rank_value(new, "new_jobs"))
    if delta.field == "workers":
        return _figure_share(old.workers_affected or 0, new.workers_affected or 0)
    return {"warn": weights.warn, "section": weights.section, "pay": weights.pay, "money": weights.money}.get(
        delta.field, weights.floor
    )


def change_share(old: Entry, new: Entry, weights: RankingSettings) -> float:
    """The share of a business its biggest change touches, at least `weights.floor`.

    Args:
        old: The entry in the previous report.
        new: The entry in this report.
        weights: The ranking settings.

    Returns:
        From `weights.floor` to 1.
    """
    shares = [delta_share(d, old, new, weights) for d in deltas(old, new)]
    return max([weights.floor, *shares])


@dataclass(frozen=True)
class Ranker:
    """Orders items so the biggest changes come first: one rule for every list.

    Attributes:
        weights: How much each kind of change counts (`[ranking]`).
        previous: Current key to the matching entry in the previous report.
    """

    weights: RankingSettings = field(default_factory=RankingSettings)
    previous: Mapping[str, Entry] = field(default_factory=dict)

    def importance(self, item: Item, measure: str) -> float:
        """How much an item matters: its size, times the share its change touches if updated.

        Size counts on a tenfold scale (`log10(size + 10)`), so 10 jobs
        count 1.3, 100 count 2, and 9,000 count about 4. A giant business
        then can't outrank everything with any small edit, and a business
        with no figure still counts 1.

        Args:
            item: The item.
            measure: The figure that sizes it, as for `rank_value`.

        Returns:
            The importance; higher comes first.
        """
        size = math.log10(rank_value(item.entry, measure) + 10)
        old = self.previous.get(item.entry.key)
        if item.status != "updated" or old is None:
            return size
        return size * change_share(old, item.entry, self.weights)

    def key(self, item: Item, measure: str) -> tuple[float, ...]:
        """A sort key: status, then (if unchanged) most recently changed first, then importance, then ties.

        Args:
            item: The item.
            measure: The figure that sizes it, as for `rank_value`.

        Returns:
            The key; smaller comes first.
        """
        e = item.entry
        return (
            STATUS_ORDER[item.status],
            item.since_order,
            -self.importance(item, measure),
            -rank_value(e, "jobs"),
            -rank_value(e, "money"),
        )


def matches(entry: Entry, audience: Audience, settings: Settings) -> bool:
    """Check an entry against an audience's filters and the county filter.

    Args:
        entry: An entry.
        audience: The audience.
        settings: Newsletter settings.

    Returns:
        True if the entry belongs in the audience's section.
    """
    if entry.section.value not in audience.sections:
        return False
    if settings.counties and entry.county not in settings.counties:
        return False
    if audience.categories and entry.category not in audience.categories:
        return False
    if audience.stages and entry.stage not in audience.stages:
        return False
    return not audience.fact_kinds or bool(entry.facts_of(*audience.fact_kinds))


def item_date(entry: Entry) -> str:
    """When an item happens: the latest date in its first sentence, or its event or promised date.

    "Between August 3, 2026 and August 28, 2026" gives August 28, when the
    last workers go.

    Args:
        entry: An entry.

    Returns:
        An ISO date, or "" if the entry gives none.
    """
    sentences = split_sentences(entry.text)
    found = [period_end(m) for m in DATE_PATTERN.finditer(sentences[0] if sentences else "") if m.group("month_year")]
    dates = [d.isoformat() for d in found if d] + [d for d in (entry.event_date, entry.expected_date) if d]
    return max(dates, default="")


def in_window(item: Item, audience: Audience, as_of: str) -> bool:
    """Whether an item is recent enough for a section with `past_days`.

    Args:
        item: The item.
        audience: Its section.
        as_of: The report's date, ISO.

    Returns:
        True when the section has no window, the item is dated within it
        or later, or it is undated but new or updated since the last report.
    """
    if not audience.past_days:
        return True
    when = item_date(item.entry)
    if not when:
        return item.status in ("new", "updated")
    return when >= (date.fromisoformat(as_of) - timedelta(days=audience.past_days)).isoformat()


GENERIC_JOB_WORDS = frozenset({
    "job", "worker", "employee", "people", "person", "position", "staff", "employment", "workforce",
    "hire", "opening", "member", "listing", "personnel",
})  # fmt: skip
"""Jobs nouns that name no particular role."""


def named_roles(entry: Entry) -> list[str]:
    """Jobs phrases that name a role, such as "at least six new bus drivers".

    The report rarely names roles; most figures say only "jobs" or
    "workers", and those are left out.

    Args:
        entry: An entry.

    Returns:
        The phrases, in order.
    """
    return [f.phrase for f in entry.facts if f.is_jobs and f.unit and f.unit not in GENERIC_JOB_WORDS]


def context_sentence(entry: Entry) -> str:
    """DOL's own first sentence for an entry: usually the main event.

    Args:
        entry: An entry.

    Returns:
        The sentence, cut at a word boundary near `CONTEXT_CHARS`.

    Examples:
        >>> from cbw.models import Entry, Section
        >>> context_sentence(Entry("A", "A", Section.LAYOFFS, "A closed. It had 5 workers."))
        'A closed.'
    """
    sentences = split_sentences(entry.text)
    sentence = sentences[0] if sentences else entry.text
    if len(sentence) <= CONTEXT_CHARS:
        return sentence
    return sentence[:CONTEXT_CHARS].rsplit(" ", 1)[0].rstrip(",;") + "..."


def model_data(item: Item) -> dict:
    """Describe an item for the model, with only facts from the report.

    Args:
        item: The item.

    Returns:
        A JSON-ready dict.
    """
    e = item.entry
    data: dict[str, object] = {
        "business": e.business,
        "status": item.status,
        "section": e.section.title,
        "place": ", ".join(p for p in (e.town, e.county) if p),
        "category": e.category,
        "stage": stage_label(e.stage),
        "reason": e.reason,
        "figures": [f.phrase for f in e.facts if f.kind not in ("other", "durations")],
        "promised_date": e.expected_when,
        "warn_notice": e.warn_notice,
        "union": e.union,
        "text": e.text[:SUMMARY_CHARS],
    }
    if item.track:
        data["first_listed_in_archive"] = item.track.first_seen
        data["reports_listed_in"] = len(item.track.appearances)
    return {k: v for k, v in data.items() if v not in ("", [], False, None)}
