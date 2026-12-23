"""Track every entry across all reports and write `entries.csv`."""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from pathlib import Path

from cbw.knowledge import track_businesses
from cbw.models import Entry, Report

CSV_COLUMNS = [
    "business_id", "key", "business", "section", "stage", "category", "town", "county", "addresses", "first_seen",
    "last_seen", "in_latest", "reports", "workers_affected", "jobs_new", "expected_date", "reason", "warn_notice",
    "text",
]  # fmt: skip
"""Column order of `entries.csv`."""


@dataclass
class HistoryRow:
    """One business's history across reports.

    Attributes:
        business_id: The business's id, as in each report's entries and its page's address.
        key: Entry key.
        business: Name as printed in the latest report that has it, with straight apostrophes.
        section: Section value in that report.
        stage: Stage id in that report.
        category: Industry category in that report.
        town: Town in that report.
        county: County in that report.
        addresses: Street addresses, separated by "; ".
        first_seen: Id of the first report with the entry.
        last_seen: Id of the last report with the entry.
        in_latest: Whether the latest report has the entry.
        reports: Number of reports with the entry.
        workers_affected: Latest stated count, or "" if none.
        jobs_new: Largest new-jobs figure in the latest text, or "" if none.
        expected_date: Latest promised date (ISO), or "".
        reason: Latest stated reason, or "".
        warn_notice: Latest WARN flag.
        text: Latest text.
    """

    business_id: str
    key: str
    business: str
    section: str
    stage: str | None
    category: str
    town: str | None
    county: str | None
    addresses: str
    first_seen: str
    last_seen: str
    in_latest: bool
    reports: int
    workers_affected: int | str
    jobs_new: int | str
    expected_date: str | None
    reason: str | None
    warn_notice: bool
    text: str


def largest_new_jobs(entry: Entry) -> int | str:
    """Return the largest new-jobs figure an entry states.

    The largest, not the sum, because entries often restate a total
    ("200 jobs, including 40 new ones").

    Args:
        entry: An entry with facts.

    Returns:
        The number, or "" if the entry states none.
    """
    values = [f.value_max or f.value for f in entry.facts_of("jobs_new") if f.value is not None]
    return int(max(values)) if values else ""


def build_history(reports: list[Report]) -> list[HistoryRow]:
    """Build one row per business seen in any report.

    Businesses are grouped by `track_businesses`, as on the website, so the
    same name in a different town is a different row, and a renamed entry
    stays one row.

    Args:
        reports: Reports in chronological order.

    Returns:
        Rows sorted by section, then key, then town.
    """
    latest = reports[-1].report_id if reports else ""
    rows = []
    for track in track_businesses(reports):
        e = track.latest
        rows.append(
            HistoryRow(
                business_id=track.slug,
                key=e.key,
                business=e.business.replace("’", "'"),
                section=e.section.value,
                stage=e.stage,
                category=e.category,
                town=e.town,
                county=e.county,
                addresses="; ".join(e.addresses),
                first_seen=track.first_seen,
                last_seen=track.last_seen,
                in_latest=track.last_seen == latest,
                reports=len(track.appearances),
                workers_affected=e.workers_affected or "",
                jobs_new=largest_new_jobs(e),
                expected_date=e.expected_date,
                reason=e.reason,
                warn_notice=e.warn_notice,
                text=e.text,
            )
        )
    return sorted(rows, key=lambda r: (r.section, r.key, r.town or ""))


def write_history_csv(rows: list[HistoryRow], path: Path) -> None:
    """Write history rows as CSV.

    Args:
        rows: Rows from `build_history`.
        path: Output file; parent folders are created.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))
