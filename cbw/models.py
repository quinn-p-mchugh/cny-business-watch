"""Data types shared by every pipeline stage.

Each stage passes these typed objects to the next one. Only the
`to_dict`/`from_dict` methods know about the JSON layout in
`data/reports/*.json`.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from enum import Enum
from typing import Any


class Section(str, Enum):
    """A section of the DOL report. Values are stable JSON identifiers.

    Attributes:
        EXPANSIONS: Expansions, openings, and recalls.
        LAYOFFS: Layoffs and closings.
        LABOR_DISPUTES: Labor disputes and union activity.
    """

    EXPANSIONS = "expansions"
    LAYOFFS = "layoffs"
    LABOR_DISPUTES = "labor_disputes"

    @property
    def title(self) -> str:  # type: ignore[override]  # replaces str.title(), which sections never use
        """Human-readable section title used in reports."""
        return SECTION_TITLES[self]

    @property
    def quoted(self) -> str:
        """The section title in double quotes, for naming it in a sentence."""
        return f'"{self.title}"'


SECTION_TITLES: dict[Section, str] = {
    Section.EXPANSIONS: "Expansions, Openings, Recalls",
    Section.LAYOFFS: "Layoffs, Closings",
    Section.LABOR_DISPUTES: "Labor Disputes/Union Activity",
}


def blanks_to_none(obj: Any) -> None:
    """Store a missing text value as None, never "", so the data has one rule for "missing".

    Args:
        obj: A dataclass instance; its optional text fields are changed in place.
    """
    for f in fields(obj):
        if f.type == "str | None" and getattr(obj, f.name) == "":
            setattr(obj, f.name, None)


@dataclass
class Fact:
    """One number in an entry, with what it counts.

    Attributes:
        kind: What the number is. Jobs figures are "jobs_new",
            "jobs_lost", "jobs_retained", "jobs_existing", or "jobs" (kind
            unclear). Others: "money", "wage", "area_sqft", "acres",
            "power_mw", "percent", the noun groups in `config/facts.toml`
            (such as "rooms" or "locations"), or "other" when nothing matched.
        value: The number; dollar amounts in dollars ("$13 million" is
            13000000).
        value_max: Upper end of a range ("80 to 100"), or None.
        qualifier: Words before the number, such as "at least" or "about",
            or None.
        unit: Counted noun (lemma), "USD", or the quantity kind, or None.
        verb: Governing verb (lemma), for counts, or None.
        phrase: The words as printed, for example "40 new jobs".
        sentence: The sentence the number is in.
    """

    kind: str
    value: float | None
    value_max: float | None = None
    qualifier: str | None = None
    unit: str | None = None
    verb: str | None = None
    phrase: str = ""
    sentence: str = ""

    def __post_init__(self) -> None:
        """Store missing text as None."""
        blanks_to_none(self)

    @property
    def is_jobs(self) -> bool:
        """Whether this is a jobs figure of any kind."""
        return self.kind.startswith("jobs")


@dataclass
class DateMention:
    """One date in an entry, such as "spring 2027" or "May 8, 2025".

    Attributes:
        kind: "promise" when the entry says something will happen by then
            (future wording before the date, outside reported speech; see
            `cbw.dates.date_mentions`), else "stated".
        when: The date as printed.
        date: ISO last day of the period: "spring 2027" is "2027-06-20",
            "March 2025" is "2025-03-31", "by 2025" is "2025-12-31".
        start: ISO first day the period could arrive ("spring 2027" is
            "2027-03-20"); the same as `date` for a full date or a year
            (see `cbw.dates.earliest_date`).
        sentence: The sentence the date is in.
    """

    kind: str
    when: str
    date: str
    start: str
    sentence: str


@dataclass
class Entry:
    """One business paragraph from the report.

    Attributes:
        key: Stable identifier used to match the entry across reports,
            derived from the business name (for example "TRADER JOE").
        business: Business name to show: as printed (for example "TRADER JOE'S"),
            unless `config/names.toml` corrects it.
        section: Report section the entry appears in.
        text: Full paragraph text, normalized.
        business_id: The business's id across every report, the same as its
            page's address (`site/businesses/<business_id>.html`), from
            `cbw.knowledge.track_businesses`; None until the reports are
            linked, and in a report held back from publishing.
        county: County named in the entry, or None when none is stated.
        town: Town, village, or city named with the county, or None.
        addresses: Street addresses in the entry, as printed.
        category: Industry, from `config/categories.toml`.
        expected_date: ISO end of the promised date to watch, picked from
            `dates` (see `cbw.dates.promised_date`; "spring 2027" is
            "2027-06-20"), or None.
        expected_when: That date as printed, for example "spring 2027", or None.
        event_date: ISO date of the first month-and-year date in the entry,
            past or future ("laid off on May 8, 2025"), or None.
        event_when: That date as printed, or None.
        dates: Every date in the entry, in reading order.
        facts: Every number in the entry, classified.
        stage: What is happening, as a stage id from `config/events.toml`
            ("proposed", "opened", "closing", and so on), or None.
        reason: The reason the entry gives ("due to recent tariffs"), or None.
        reason_theme: The reason's broad theme ("Tariffs and trade"), or None.
        workers_affected: Workers affected by a layoff or closing, when the
            entry states a number. Only set for layoff entries.
        warn_notice: Whether the entry mentions a WARN notice.
        union: Union named in the entry, or None.
        stale_flags: Sentences that promise a date already past.
        low_confidence: True when no business name could be found.
        name_as_printed: Business name exactly as the report prints it. The
            key comes from this, so corrections never change keys.
    """

    key: str
    business: str
    section: Section
    text: str
    business_id: str | None = None
    county: str | None = None
    town: str | None = None
    addresses: list[str] = field(default_factory=list)
    category: str = ""
    expected_date: str | None = None
    expected_when: str | None = None
    event_date: str | None = None
    event_when: str | None = None
    dates: list[DateMention] = field(default_factory=list)
    facts: list[Fact] = field(default_factory=list)
    stage: str | None = None
    reason: str | None = None
    reason_theme: str | None = None
    workers_affected: int | None = None
    warn_notice: bool = False
    union: str | None = None
    stale_flags: list[str] = field(default_factory=list)
    low_confidence: bool = False
    name_as_printed: str = ""

    def __post_init__(self) -> None:
        """Store missing text as None."""
        blanks_to_none(self)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-ready dict.

        Returns:
            The entry as plain Python types.
        """
        d = asdict(self)
        d["section"] = self.section.value
        return d

    def facts_of(self, *kinds: str) -> list[Fact]:
        """Return the entry's facts of the given kinds, in reading order.

        Args:
            *kinds: Fact kinds.

        Returns:
            Matching facts.
        """
        return [f for f in self.facts if f.kind in kinds]

    def shown_facts(self, *kinds: str) -> list[Fact]:
        """Return the facts to show, leaving out one already inside an earlier phrase.

        "29 part-time workers" stays out after "13 full-time and 29 part-time
        workers", but still counts in totals through `facts_of`.

        Args:
            *kinds: Fact kinds, or none for every fact.

        Returns:
            Facts in reading order.
        """
        shown: list[Fact] = []
        for f in self.facts_of(*kinds) if kinds else self.facts:
            if not any(f.phrase in s.phrase for s in shown):
                shown.append(f)
        return shown

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Entry:
        """Rebuild an entry from `to_dict` output.

        Args:
            d: A dict produced by `to_dict`.

        Returns:
            The reconstructed entry.
        """
        facts = [Fact(**f) for f in d.get("facts", [])]
        dates = [DateMention(**m) for m in d.get("dates", [])]
        return cls(**{**d, "section": Section(d["section"]), "facts": facts, "dates": dates})


@dataclass
class Report:
    """One parsed copy of DOL's report, from one PDF.

    Attributes:
        report_id: Archive file stem, usually the update date
            (for example "2026-11-23"), with "-2" etc. for same-day reissues.
        report_date: ISO date from the "Latest update on" line.
        report_month: Report label such as "November 2026".
        pages: Page count of the PDF.
        entries: Entries in reading order.
        labor_disputes_note: Free text under Labor Disputes, such as
            "None to report.", or None.
        warnings: Parser warnings worth showing to a reader.
    """

    report_id: str
    report_date: str
    report_month: str
    pages: int
    entries: list[Entry]
    labor_disputes_note: str | None = None
    warnings: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Store missing text as None."""
        blanks_to_none(self)

    def in_section(self, section: Section) -> list[Entry]:
        """Return the entries in one section, in reading order.

        Args:
            section: The section to select.

        Returns:
            Matching entries.
        """
        return [e for e in self.entries if e.section is section]

    def by_key(self) -> dict[str, Entry]:
        """Index entries by key.

        Returns:
            A dict from entry key to entry.
        """
        return {e.key: e for e in self.entries}

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-ready dict.

        Returns:
            The report as plain Python types.
        """
        d = asdict(self)
        d["entries"] = [e.to_dict() for e in self.entries]
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Report:
        """Rebuild a report from `to_dict` output.

        Args:
            d: A dict produced by `to_dict`.

        Returns:
            The reconstructed report.
        """
        return cls(**{**d, "entries": [Entry.from_dict(e) for e in d["entries"]]})
