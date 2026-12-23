"""A searchable, sortable table of every entry in an edition, for the site.

One self-contained HTML page per edition (`site/tables/<edition>.html`),
with no external scripts or styles. It is built for screen readers and
keyboards first: real form labels, a native table with a caption and
column headers, sort buttons that announce their state, and a live
result count. Without JavaScript the full table still shows.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from cbw.charts import jobs_added, jobs_lost
from cbw.compare import Comparison
from cbw.events import stage_label
from cbw.knowledge import Track
from cbw.models import Edition, Entry, Section
from cbw.newsletter.select import context_sentence, named_roles
from cbw.prose import display_name, long_date, readable_text, report_name, where
from cbw.templates import render

STILL_LISTED, OFF_THE_LIST = "Still listed", "Off the list"
"""Values of the businesses table's "Latest report" filter."""


@dataclass(frozen=True)
class Listing:
    """When a business was first and last listed, for the businesses table.

    Attributes:
        first: Id of the first edition that listed it.
        last: Id of the last edition that listed it.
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
        return entry.expected_date, entry.expected_when
    return entry.event_date, entry.event_when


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
        status: "New", "Updated", or "Unchanged" since the last edition; on the
            businesses table, "Still listed" or "Off the list"; or "".
        profile: Link to the business's profile page, or "".
        listing: When the business was first and last listed, for the
            businesses table. None on an edition's table.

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
        "what": readable_text(context_sentence(entry), entry),
        "roles": "; ".join(named_roles(entry)),
        "reason": entry.reason[:1].upper() + entry.reason[1:],
        "stage": stage_label(entry.stage),
        "category": entry.category,
        "place": where(entry),
        "jobs": jobs_text,
        "pay": pay,
        "date": date_text,
        "first": long_date(listing.first[:10]) if listing else "",
        "last": long_date(listing.last[:10]) if listing else "",
    }


def entry_statuses(edition: Edition, comparison: Comparison | None) -> dict[str, str]:
    """Each entry's status since the last edition: "New", "Updated", or "Unchanged".

    Args:
        edition: The edition.
        comparison: Its comparison with the previous edition, or None.

    Returns:
        Entry key to status; empty for a first edition, which has nothing to compare.
    """
    if comparison is None or comparison.baseline:
        return {}
    added, changed = set(comparison.added), set(comparison.updated)
    return {e.key: "New" if e.key in added else "Updated" if e.key in changed else "Unchanged" for e in edition.entries}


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
    edition: Edition,
    back_link: str,
    comparison: Comparison | None = None,
    profiles: dict[str, str] | None = None,
    since: str = "",
    footer: str = "",
) -> str:
    """Build an edition's table page.

    Args:
        edition: The edition.
        back_link: Relative link to the edition's report page.
        comparison: The edition compared with the previous one, for the status filter.
        profiles: Entry key to business profile slug, for links on business names.
        since: The previous report's date (ISO), to name it on the status filter.
        footer: HTML for the end of the page, such as the site footer, or "".

    Returns:
        A complete HTML document.
    """
    profiles = profiles or {}
    statuses = entry_statuses(edition, comparison)
    entries = [x for x in edition.entries if x.section is not Section.LABOR_DISPUTES]
    rows = [
        row_data(x, statuses.get(x.key, ""), f"../businesses/{profiles[x.key]}.html" if x.key in profiles else "")
        for x in entries
    ]
    return render(
        "table/edition.html",
        noun="entries",
        count=len(entries),
        filters=_filters(entries),
        pay_filter=True,
        rows=rows,
        footer=footer,
        date=long_date(edition.edition_date),
        report_page=back_link,
        report_name=report_name(edition),
        since=long_date(since) if since else "",
        statuses=["New", "Updated", "Unchanged"] if statuses else [],
    )


def businesses_page(tracks: list[Track], latest_edition: str, footer: str = "") -> str:
    """Build the table of every business the reports have listed, one row per business.

    Each row shows the business's latest entry, with when it was first and
    last listed. Labor disputes are left out, as on an edition's table.

    Args:
        tracks: Business tracks.
        latest_edition: Id of the newest edition.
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
            STILL_LISTED if t.last_seen == latest_edition else OFF_THE_LIST,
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
        latest=long_date(latest_edition[:10]),
        statuses=[STILL_LISTED, OFF_THE_LIST],
    )


def write_businesses_table(site_dir: Path, tracks: list[Track], latest_edition: str, footer: str = "") -> Path:
    """Write the businesses table as the business profiles' index page.

    Args:
        site_dir: The `site/` folder.
        tracks: Business tracks.
        latest_edition: Id of the newest edition.
        footer: HTML added at the end of the page, such as the site footer.

    Returns:
        The page's path.
    """
    path = site_dir / "businesses" / "index.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(businesses_page(tracks, latest_edition, footer), encoding="utf-8")
    return path


def write_table(
    site_dir: Path,
    edition: Edition,
    comparison: Comparison | None = None,
    profiles: dict[str, str] | None = None,
    footer: str = "",
    since: str = "",
) -> Path:
    """Write an edition's table page.

    Args:
        site_dir: The `site/` folder.
        edition: The edition.
        comparison: Its comparison with the previous edition, for the status filter.
        profiles: Entry key to business profile slug.
        footer: HTML added at the end of the page, such as the site footer.
        since: The previous report's date (ISO), to name it on the status filter.

    Returns:
        The page's path.
    """
    folder = site_dir / "tables"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{edition.edition_id}.html"
    page = table_page(edition, f"../editions/{edition.edition_id}.html", comparison, profiles, since, footer)
    path.write_text(page, encoding="utf-8")
    return path
