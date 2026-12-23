"""Searchable, sortable tables for the site: of every entry in a report, every business, and every report.

One self-contained HTML page per report (`site/tables/<report>.html`),
with no external scripts or styles. It is built for screen readers and
keyboards first: real form labels, a native table with a caption and
column headers, sort buttons that announce their state, and a live
result count. Without JavaScript the full table still shows.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from cbw.charts import NewJobs, jobs_added, jobs_lost
from cbw.compare import Comparison
from cbw.events import stage_label
from cbw.knowledge import Track
from cbw.models import Entry, Report, Section
from cbw.newsletter.select import context_sentence, named_roles
from cbw.prose import display_name, long_date, quoted, readable_text, report_name, upper_first, where
from cbw.site import SiteInfo
from cbw.templates import render

STILL_LISTED, OFF_THE_LIST = "Still listed", "Off the list"
"""Values of the businesses table's "Latest report" filter."""


@dataclass(frozen=True)
class Listing:
    """When a business was first and last listed, for the businesses table.

    Attributes:
        first: Id of the first report that listed it.
        last: Id of the last report that listed it.
    """

    first: str
    last: str


def _when(entry: Entry) -> tuple[str, str]:
    """The entry's date for sorting and as printed: promised date, else event date.

    Args:
        entry: An entry.

    Returns:
        (ISO date, date as printed); ("", "") when it gives none.
    """
    if entry.expected_date:
        return entry.expected_date, entry.expected_when or ""
    return entry.event_date or "", entry.event_when or ""


def _jobs(entry: Entry) -> tuple[int, str]:
    """A signed jobs figure for sorting, and its text.

    Args:
        entry: An entry.

    Returns:
        (jobs added, or minus workers affected; the figure as text).
    """
    if entry.section is Section.LAYOFFS:
        n = jobs_lost(entry)
        return -n, (f"{n:,} affected" if n else "")
    n = jobs_added(entry)
    return n, (f"{n:,} new" if n else "")


def reason_theme_label(entry: Entry) -> str:
    """The reason theme as the reasons chart labels it, or "" if no reason is given.

    Args:
        entry: An entry.

    Returns:
        The label.
    """
    return entry.reason_theme or ("Other reason" if entry.reason else "")


def row_data(entry: Entry, status: str = "", profile: str = "", listing: Listing | None = None) -> dict:
    """One table row's values, for `templates/table/`: data attributes for filtering and sorting, and its cells.

    Args:
        entry: An entry.
        status: "New", "Updated", or "Unchanged" since the last report; on the
            businesses table, "Still listed" or "Off the list"; or "".
        profile: Link to the business's profile page, or "".
        listing: When the business was first and last listed, for the
            businesses table. None on a report's table.

    Returns:
        The row's values.
    """
    kind = "Opening" if entry.section is Section.EXPANSIONS else "Closing"
    date_key, date_text = _when(entry)
    jobs_key, jobs_text = _jobs(entry)
    pay = "; ".join(f.phrase for f in entry.facts_of("wage"))
    attrs = {
        "data-kind": kind,
        "data-category": entry.category,
        "data-county": entry.county or "Not stated",
        "data-stage": stage_label(entry.stage),
        "data-pay": "yes" if pay else "no",
        "data-date": date_key,
        "data-jobs": str(jobs_key),
        "data-business": display_name(entry.business),
        "data-town": entry.town,
        "data-theme": reason_theme_label(entry),
        "data-status": status,
    }
    if listing:
        # The entry's words, so search still finds them without the "What is happening" column.
        attrs |= {"data-first": listing.first, "data-last": listing.last, "data-text": readable_text(entry.text, entry)}
    return {
        "attrs": attrs,
        "name": display_name(entry.business),
        "profile": profile,
        "kind": kind,
        "what": quoted(readable_text(context_sentence(entry), entry)),
        "roles": upper_first("; ".join(named_roles(entry))),
        "reason": (entry.reason or "")[:1].upper() + (entry.reason or "")[1:],
        "stage": stage_label(entry.stage),
        "category": entry.category,
        "place": where(entry),
        "jobs": jobs_text,
        "pay": pay,
        "date": date_text,
        "first": long_date(listing.first[:10]) if listing else "",
        "last": long_date(listing.last[:10]) if listing else "",
    }


def entry_statuses(report: Report, comparison: Comparison | None) -> dict[str, str]:
    """Each entry's status since the last report: "New", "Updated", or "Unchanged".

    Args:
        report: The report.
        comparison: Its comparison with the previous report, or None.

    Returns:
        Entry key to status; empty for a first report, which has nothing to compare.
    """
    if comparison is None or comparison.baseline:
        return {}
    added, changed = set(comparison.added), set(comparison.updated)
    return {e.key: "New" if e.key in added else "Updated" if e.key in changed else "Unchanged" for e in report.entries}


def _filters(entries: list[Entry]) -> dict[str, list[str]]:
    """Each filter's choices, drawn from the entries shown.

    Args:
        entries: The table's entries.

    Returns:
        Filter name to its choices.
    """
    return {
        "kinds": ["Opening", "Closing"],
        "categories": sorted({e.category for e in entries if e.category}),
        "counties": sorted({e.county or "Not stated" for e in entries}),
        "towns": sorted({e.town for e in entries if e.town}),
        "stages": sorted({stage_label(e.stage) for e in entries if e.stage}),
        "themes": sorted({reason_theme_label(e) for e in entries if reason_theme_label(e)}),
    }


def table_page(
    report: Report,
    back_link: str,
    comparison: Comparison | None = None,
    profiles: dict[str, str] | None = None,
    since: str = "",
    footer: str = "",
) -> str:
    """Build a report's table page.

    Args:
        report: The report.
        back_link: Relative link to the report's page.
        comparison: The report compared with the previous one, for the status filter.
        profiles: Entry key to business profile slug, for links on business names.
        since: The previous report's date (ISO), to name it on the status filter.
        footer: HTML for the end of the page, such as the site footer, or "".

    Returns:
        A complete HTML document.
    """
    profiles = profiles or {}
    statuses = entry_statuses(report, comparison)
    entries = [x for x in report.entries if x.section is not Section.LABOR_DISPUTES]
    rows = [
        row_data(x, statuses.get(x.key, ""), f"../businesses/{profiles[x.key]}.html" if x.key in profiles else "")
        for x in entries
    ]
    return render(
        "table/report.html",
        noun="entries",
        count=len(entries),
        filters=_filters(entries),
        pay_filter=True,
        rows=rows,
        footer=footer,
        date=long_date(report.report_date),
        report_page=back_link,
        report_name=report_name(report),
        since=long_date(since) if since else "",
        statuses=["New", "Updated", "Unchanged"] if statuses else [],
    )


def businesses_page(tracks: list[Track], latest_report: str, footer: str = "") -> str:
    """Build the table of every business the reports have listed, one row per business.

    Each row shows the business's latest entry, with when it was first and
    last listed. Labor disputes are left out, as on a report's table.

    Args:
        tracks: Business tracks.
        latest_report: Id of the newest report.
        footer: HTML for the end of the page, such as the site footer, or "".

    Returns:
        A complete HTML document.
    """
    shown = sorted(
        (t for t in tracks if t.latest.section is not Section.LABOR_DISPUTES),
        key=lambda t: display_name(t.latest.business).lower(),
    )
    rows = [
        row_data(
            t.latest,
            STILL_LISTED if t.last_seen == latest_report else OFF_THE_LIST,
            f"{t.slug}.html",
            Listing(t.first_seen, t.last_seen),
        )
        for t in shown
    ]
    return render(
        "table/businesses.html",
        noun="businesses",
        count=len(shown),
        filters=_filters([t.latest for t in shown]),
        pay_filter=False,
        rows=rows,
        footer=footer,
        latest=long_date(latest_report[:10]),
        statuses=[STILL_LISTED, OFF_THE_LIST],
    )


def write_businesses_table(site_dir: Path, tracks: list[Track], latest_report: str, footer: str = "") -> Path:
    """Write the businesses table as the business profiles' index page.

    Args:
        site_dir: The `site/` folder.
        tracks: Business tracks.
        latest_report: Id of the newest report.
        footer: HTML added at the end of the page, such as the site footer.

    Returns:
        The page's path.
    """
    path = site_dir / "businesses" / "index.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(businesses_page(tracks, latest_report, footer), encoding="utf-8")
    return path


def write_table(
    site_dir: Path,
    report: Report,
    comparison: Comparison | None = None,
    profiles: dict[str, str] | None = None,
    footer: str = "",
    since: str = "",
) -> Path:
    """Write a report's table page.

    Args:
        site_dir: The `site/` folder.
        report: The report.
        comparison: Its comparison with the previous report, for the status filter.
        profiles: Entry key to business profile slug.
        footer: HTML added at the end of the page, such as the site footer.
        since: The previous report's date (ISO), to name it on the status filter.

    Returns:
        The page's path.
    """
    folder = site_dir / "tables"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{report.report_id}.html"
    page = table_page(report, f"../reports/{report.report_id}.html", comparison, profiles, since, footer)
    path.write_text(page, encoding="utf-8")
    return path


@dataclass(frozen=True)
class ReportRow:
    """One report's row in the table of all reports.

    Attributes:
        report: The report.
        listed: Businesses in the report, counted as on the home page.
        comparison: The report compared with the one before it.
        jobs: Jobs figures of the businesses new in it.
    """

    report: Report
    listed: int
    comparison: Comparison
    jobs: NewJobs


def report_row_data(site: SiteInfo, row: ReportRow) -> dict:
    """One report's values, for `templates/table/reports.html`.

    Args:
        site: Site locations.
        row: The report's row.

    Returns:
        The row's values: data attributes for filtering and sorting, and its cells.
    """
    ed, c = row.report, row.comparison
    numbers = (
        {}
        if c.baseline
        else {
            "new": len(c.added),
            "updated": len(c.updated),
            "removed": len(c.removed),
            "added": row.jobs.added,
            "lost": row.jobs.lost,
        }
    )
    attrs = {"data-date": ed.report_id, "data-year": ed.report_date[:4], "data-listed": str(row.listed)}
    attrs |= {f"data-{k}": str(v) for k, v in numbers.items()}
    return {
        "attrs": attrs,
        "name": report_name(ed),
        "profile": f"{ed.report_id}.html",
        "date": long_date(ed.report_date),
        "table": f"../tables/{ed.report_id}.html",
        "pdf": site.pdf_url(ed.report_id),
        "listed": f"{row.listed:,}",
        "counts": [f"{n:,}" for n in numbers.values()],
        "left_out": "" if c.baseline else row.jobs.note,
    }


def reports_page(site: SiteInfo, rows: list[ReportRow], footer: str = "") -> str:
    """Build the table of all reports, newest first.

    Args:
        site: Site locations.
        rows: One per report, in any order.
        footer: HTML for the end of the page, such as the site footer, or "".

    Returns:
        A complete HTML document.
    """
    data = [report_row_data(site, r) for r in sorted(rows, key=lambda r: r.report.report_id, reverse=True)]
    return render(
        "table/reports.html",
        noun="reports",
        count=len(data),
        filters={},
        pay_filter=False,
        rows=data,
        footer=footer,
        years=sorted({r["attrs"]["data-year"] for r in data}, reverse=True),
        first=min((r.report.report_date for r in rows), default=""),
        last=max((r.report.report_date for r in rows), default=""),
        notes=[r for r in data if r["left_out"]],
    )


def write_reports_table(site_dir: Path, site: SiteInfo, rows: list[ReportRow], footer: str = "") -> Path:
    """Write the table of all reports, `site/reports/index.html`.

    Args:
        site_dir: The `site/` folder.
        site: Site locations.
        rows: One per report.
        footer: HTML added at the end of the page, such as the site footer.

    Returns:
        The page's path.
    """
    path = site_dir / "reports" / "index.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(reports_page(site, rows, footer), encoding="utf-8")
    return path
