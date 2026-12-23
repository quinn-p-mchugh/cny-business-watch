"""Follow each business across reports and export what is known about it.

Three outputs, rebuilt from scratch on every build:

- `site/businesses/<slug>.md`: one profile per business, with every report
  it appeared in and how its wording changed. These are the history an LLM
  (or a person) cannot get from any single PDF. The site shows them as
  pages; on GitHub they read as plain Markdown.
- `data/graph.json`: the same facts as nodes and edges (business, town,
  county, category, union, report), in the plain node-link layout that
  graph tools such as NetworkX, Gephi, and Cytoscape read.
- `site/llms.txt`: an index of the data files for AI tools, following the
  llms.txt convention (https://llmstxt.org).

Entries are linked from one report to the next with `compare_reports`,
so a renamed entry keeps its history.
"""

from __future__ import annotations

import json
import re
import shutil
import tomllib
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

from cbw.changes import DONE_STAGES, change_text, deltas, largest_phrase, word_diff
from cbw.compare import compare_reports, same_text
from cbw.events import stage_label
from cbw.models import Entry, Report
from cbw.prose import (
    WARN_NOTE,
    bold_name,
    display_name,
    entry_anchor,
    long_date,
    pay_phrase,
    quoted,
    readable_text,
    report_name,
    upper_first,
)
from cbw.site import SITE_DESCRIPTION, SITE_TITLE, SiteInfo
from cbw.templates import render

if TYPE_CHECKING:
    import altair as alt

    from cbw.charts import ChartInfo

METADATA_PATH = Path(__file__).resolve().parents[1] / "config" / "business_metadata.toml"
"""What the maintainer writes about each business, by profile slug (see `business_metadata`)."""

GRAPH_FORMAT = "node-link"
"""The graph layout: {"nodes": [...], "edges": [...]}, one object per node and edge."""


@dataclass
class Appearance:
    """One report's entry for a business.

    Attributes:
        report: The report.
        entry: The business's entry in it.
    """

    report: Report
    entry: Entry


@dataclass
class Track:
    """A business's entries across reports, oldest first.

    Attributes:
        slug: File-name-safe id, stable as long as the first key is.
        appearances: Its entries, one per report it appeared in.
    """

    slug: str
    appearances: list[Appearance] = field(default_factory=list)

    @property
    def latest(self) -> Entry:
        """The most recent entry."""
        return self.appearances[-1].entry

    @property
    def first_seen(self) -> str:
        """Id of the first report with the business."""
        return self.appearances[0].report.report_id

    @property
    def last_seen(self) -> str:
        """Id of the last report with the business."""
        return self.appearances[-1].report.report_id

    @property
    def unchanged_since(self) -> str:
        """Date (ISO) of the report where a fact last changed, or that first listed the business.

        A fact is what `cbw.changes.deltas` compares, the same test as
        `Comparison.updated`, so a business shown as unchanged has been
        unchanged since this report. Wording-only edits don't reset it.
        "" when that report is its latest one: it is new or updated there.
        """
        pairs = list(zip(self.appearances, self.appearances[1:], strict=False))
        changed = [now for before, now in pairs if deltas(before.entry, now.entry)]
        since = changed[-1] if changed else self.appearances[0]
        return "" if since is self.appearances[-1] else since.report.report_date


def slugify(key: str) -> str:
    """Make a file-name-safe id from an entry key.

    Args:
        key: An entry key.

    Returns:
        Lower-case letters, digits, and hyphens.

    Examples:
        >>> slugify("CHARCOAL GRILL & MODERN BUFFET #2")
        'charcoal-grill-modern-buffet-2'
    """
    return re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")


def _new_track(key: str, used: set[str]) -> Track:
    """Start a track with a slug not used yet.

    Args:
        key: The first entry key of the business.
        used: Slugs already taken; the new one is added.

    Returns:
        An empty track with its slug.
    """
    slug, n = slugify(key), 2
    while slug in used:
        slug, n = f"{slugify(key)}-{n}", n + 1
    used.add(slug)
    return Track(slug=slug)


def track_businesses(reports: list[Report]) -> list[Track]:
    """Link each report's entries to the previous report's.

    Args:
        reports: Reports, oldest first.

    Returns:
        One track per business, in order of first appearance.
    """
    tracks: list[Track] = []
    used: set[str] = set()
    by_key: dict[str, Track] = {}
    previous: Report | None = None
    for report in reports:
        matches = compare_reports(previous, report).matches if previous else {}
        current: dict[str, Track] = {}
        for entry in report.entries:
            old_key = matches.get(entry.key)
            track = by_key[old_key] if old_key else _new_track(entry.key, used)
            if not old_key:
                tracks.append(track)
            track.appearances.append(Appearance(report, entry))
            current[entry.key] = track
        by_key, previous = current, report
    return tracks


Link = Callable[[Report], str]
"""Returns the address of a report's page, or "" for no link."""


def report_heading(report: Report) -> str:
    """A report's name in words, such as "Report of November 23, 2026".

    Args:
        report: A report.

    Returns:
        The heading text.
    """
    return report_name(report)


def _entry_link(link: Link, appearance: Appearance) -> str:
    """The address of a business's own line in a report page, or "".

    Args:
        link: Address of each report's page.
        appearance: The business in one report.

    Returns:
        The address with the entry's anchor.
    """
    url = link(appearance.report)
    return f"{url}#{entry_anchor(appearance.entry)}" if url else ""


def change(before: Appearance, now: Appearance) -> dict:
    """What changed in a report, compared with the report before it, for the history in `templates/business/page.md`.

    Args:
        before: The business in the previous report that listed it.
        now: The business in the report described.

    Returns:
        Whether the wording is the same, and what changed (`change_summary`).
    """
    return {
        "same": same_text(before.entry.text, now.entry.text),
        "summary": change_summary(before.entry, now.entry),
    }


def change_summary(before: Entry, now: Entry) -> str:
    """What changed between two entries for the same business, in plain words, or that nothing did.

    Args:
        before: The entry in the earlier report.
        now: The entry in the later report.

    Returns:
        The sentence, such as "Expected date moved from ~~fall 2026~~ to **December 18, 2026**."
    """
    if same_text(before.text, now.text):
        return "No change."
    moved = "" if before.section is now.section else f"Moved to {now.section.quoted}. "
    return moved + (change_text(before, now) or "Only the wording changed. No dates, figures, or stages changed.")


def latest_entry(track: Track, latest_report: str, link: Link) -> dict:
    """The business's latest entry, word for word, with which report it is from.

    Args:
        track: The business's entries.
        latest_report: Id of the newest report.
        link: Address of each report's page.

    Returns:
        The values for the page's "Latest entry".
    """
    last = track.appearances[-1]
    return {
        "report": long_date(last.report.report_date),
        "url": _entry_link(link, last),
        "still_listed": track.last_seen == latest_report,
        "quote": quoted(bold_name(readable_text(last.entry.text, last.entry), last.entry)),
    }


def _history_entry(before: Appearance | None, now: Appearance, link: Link) -> dict:
    """One report in a business's history: its full text, or what changed in a sentence and then word by word.

    Args:
        before: The business in the previous report that listed it, or None for its first report.
        now: The business in this report.
        link: Address of each report's page.

    Returns:
        The values for the report's part of the page's "History".
    """
    e = now.entry
    text = readable_text(e.text, e)
    found: dict[str, Any] = {
        "heading": report_heading(now.report),
        "url": _entry_link(link, now),
        "first": before is None,
        "section": e.section.quoted,
        "text": quoted(text),
    }
    if before is not None:
        found["change"] = change(before, now)
        found["diff"] = quoted(word_diff(readable_text(before.entry.text, before.entry), text))
    return found


def history(track: Track, link: Link) -> list[dict]:
    """Each report that lists the business, newest first, with its text or what changed.

    Args:
        track: The business's entries.
        link: Address of each report's page.

    Returns:
        One item per report.
    """
    found = track.appearances
    return [_history_entry(found[i - 1] if i else None, found[i], link) for i in reversed(range(len(found)))]


def _figures(entry: Entry) -> str:
    """The figures a reader weighs a business by: money, jobs, workers affected, and pay.

    Args:
        entry: An entry.

    Returns:
        The phrases joined by commas, or "".
    """
    workers = f"{entry.workers_affected:,} workers affected" if entry.workers_affected else ""
    parts = [largest_phrase(entry, "money"), largest_phrase(entry, "jobs_new"), workers, pay_phrase(entry)]
    return ", ".join(p for p in parts if p)


def _status(track: Track, latest_report: str) -> dict:
    """Where a business stands: its stage, and its next date while that date is still ahead.

    Args:
        track: The business's entries.
        latest_report: Id of the newest report.

    Returns:
        Whether the latest report lists it, the last report that did, its stage, and its expected date or "".
    """
    last = track.appearances[-1]
    e = last.entry
    ahead = e.expected_when and e.stage not in DONE_STAGES and (e.expected_date or "") >= last.report.report_date
    return {
        "listed": track.last_seen == latest_report,
        "last_report": report_name(last.report),
        "stage": stage_label(e.stage),
        "expected": e.expected_when if ahead else "",
    }


def timeline_rows(track: Track) -> list[dict]:
    """A business's timeline rows, as its chart draws them (`cbw.newsletter.timeline.business_rows`).

    Args:
        track: The business's entries.

    Returns:
        The rows.
    """
    from cbw.newsletter.timeline import business_rows  # it imports this module, and Altair, which is slow to load

    return business_rows(track)


def _timeline_line(row: dict, entry: Entry) -> str:
    """One change on a business's timeline as a sentence: the date first, then what happened.

    Args:
        row: A main row from `timeline_rows`.
        entry: The entry it comes from.

    Returns:
        The sentence, such as "In 2030: Opening soon, $100 billion over 20
        years, 9,000 direct jobs. Earlier dates: In 2025 (report of December
        19, 2024)."
    """
    figures = _figures(entry)
    line = f"{row['date']}: {row['what']}{f', {figures}' if figures else ''}."
    moves = row.get("moves", [])
    if moves:
        line += " Earlier dates: " + upper_first("; ".join(f"{was} (report of {when})" for was, when in moves)) + "."
    return line


def timeline_groups(track: Track, rows: list[dict]) -> dict[str, list[str]]:
    """A business's timeline as sentences grouped by year, newest first: the chart's text version.

    Args:
        track: The business's entries.
        rows: Its rows from `timeline_rows`.

    Returns:
        Year to sentences, newest first in both.
    """
    entries = {a.report.report_id: a.entry for a in track.appearances}
    groups: dict[str, list[str]] = {}
    for row in sorted((r for r in rows if not r.get("segment")), key=lambda r: r["end"], reverse=True):
        groups.setdefault(row["end"][:4], []).append(_timeline_line(row, entries[row["report"]]))
    return groups


def timeline(track: Track, chart: ChartInfo | None) -> dict:
    """The timeline: the chart, with its list folded under it, or the list alone when there is no chart.

    Args:
        track: The business's entries.
        chart: Its chart, or None.

    Returns:
        The chart's HTML ("" without one) and the list, as year to sentences.
    """
    groups = timeline_groups(track, timeline_rows(track))
    if chart is None:
        return {"chart": "", "groups": groups}
    from cbw.charts import chart_embed

    return {"chart": "\n".join(chart_embed(chart, BUSINESS_CHARTS, groups)).rstrip("\n"), "groups": groups}


BUSINESS_CHARTS = "businesses"
"""The folder under `site/charts/` holding each business's timeline chart."""


@cache
def business_metadata(path: Path = METADATA_PATH) -> dict[str, dict[str, str]]:
    """What the maintainer wrote about each business, by profile slug: a description and its source.

    Args:
        path: The TOML file.

    Returns:
        Slug to fields.
    """
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def description(slug: str) -> dict | None:
    """What the maintainer wrote about the business, and where it comes from, if anything.

    Args:
        slug: The profile's slug.

    Returns:
        The description's text and source, or None.
    """
    found = business_metadata().get(slug, {})
    if not found.get("description"):
        return None
    return {"text": found["description"], "source": found.get("source", "")}


def profile_titles(tracks: list[Track]) -> dict[str, str]:
    """Name each profile, adding the place when several share a name.

    Two Starbucks become "Starbucks, North Syracuse" and "Starbucks,
    Camillus". If the town is shared too, the street address is added.

    Args:
        tracks: Business tracks.

    Returns:
        Slug to title.
    """

    def where(t: Track, detail: int) -> str:
        """Where a business is, in more detail at each level.

        Args:
            t: The business's track.
            detail: 1 for the town (or county), 2 to add the street address.

        Returns:
            The place, or "".
        """
        e = t.latest
        parts = [e.town or (f"{e.county} County" if e.county else "")]
        if detail > 1:
            parts.append(e.addresses[0] if e.addresses else "")
        return ", ".join(x for x in parts if x)

    titles = {t.slug: display_name(t.latest.business) for t in tracks}
    for detail in (1, 2):
        counts: dict[str, int] = {}
        for title in titles.values():
            counts[title] = counts.get(title, 0) + 1
        for t in tracks:
            base = display_name(t.latest.business)
            if counts[titles[t.slug]] > 1 and where(t, detail):
                titles[t.slug] = f"{base}, {where(t, detail)}"
    return titles


def key_facts(track: Track, latest_report: str) -> dict:
    """Where the business stands, what it is, where it is, and which reports list it.

    Args:
        track: The business's entries.
        latest_report: Id of the newest report.

    Returns:
        The values for the page's "Key facts".
    """
    e = track.latest
    return {
        "status": _status(track, latest_report),
        "industry": e.category,
        "where": ", ".join(x for x in (e.town, f"{e.county} County" if e.county else "") if x),
        "address": "; ".join(e.addresses),
        "reports": {
            "count": len(track.appearances),
            "first": long_date(track.first_seen[:10]),
            "last": long_date(track.last_seen[:10]),
        },
        "warn": bool(e.warn_notice),
        "warn_note": WARN_NOTE,
        "unchanged_since": _unchanged_since(track, latest_report),
    }


def _unchanged_since(track: Track, latest_report: str) -> str:
    """The report a business still listed has been unchanged since, in words.

    Args:
        track: The business's entries.
        latest_report: Id of the newest report.

    Returns:
        A date such as "December 19, 2024", or "" when the latest report
        does not list it or changed a fact (or first listed it).
    """
    since = track.unchanged_since
    return long_date(since) if since and track.last_seen == latest_report else ""


@dataclass(frozen=True)
class PageOptions:
    """How a business page is shown, beyond its facts.

    Attributes:
        title: The page heading; the business's name when empty.
        chart: The timeline chart; without one, the timeline is a list.
        top: A line of links to print under the heading, or "".
        page_title: The title for the site's front matter, or "" for none.
    """

    title: str = ""
    chart: ChartInfo | None = None
    top: str = ""
    page_title: str = ""


def business_profile(
    track: Track,
    latest_report: str,
    link: Link = lambda _: "",
    options: PageOptions | None = None,
) -> str:
    """Write one business's profile in plain words, from `templates/business/page.md`.

    Args:
        track: The business's entries.
        latest_report: Id of the newest report, to say whether the
            business is still listed.
        link: Address of each report's page, for the history headings.
        options: Heading, chart, links, and front matter.

    Returns:
        Markdown.
    """
    options = options or PageOptions()
    first = track.appearances[0]
    return (
        render(
            "business/page.md",
            page_title=options.page_title,
            title=options.title or display_name(track.latest.business),
            top=options.top,
            description=description(track.slug),
            facts=key_facts(track, latest_report),
            latest=latest_entry(track, latest_report, link),
            timeline=timeline(track, options.chart),
            history=history(track, link) if len(track.appearances) > 1 else [],
            only={"heading": report_heading(first.report), "url": _entry_link(link, first)},
        ).rstrip("\n")
        + "\n"
    )  # the history's last entry leaves a blank line; the file ends with one newline


def _node(nodes: dict[str, dict], kind: str, label: str, **attrs: object) -> str:
    """Add a node once and return its id.

    Args:
        nodes: Nodes by id; updated in place.
        kind: Node type, such as "county".
        label: Its name.
        **attrs: More fields for the node.

    Returns:
        The node id, such as "county:onondaga".
    """
    node_id = f"{kind}:{slugify(label)}"
    nodes.setdefault(node_id, {"id": node_id, "type": kind, "label": label, **attrs})
    return node_id


def _business_edges(track: Track, nodes: dict[str, dict], edges: list[dict]) -> None:
    """Add a business's node and its edges to places, category, union, and reports.

    Args:
        track: The business's entries.
        nodes: Nodes by id; updated in place.
        edges: Edges; updated in place.
    """
    e = track.latest
    business = f"business:{track.slug}"
    nodes[business] = {
        "id": business,
        "type": "business",
        "label": e.business,
        "profile": f"site/businesses/{track.slug}.md",
        "first_seen": track.first_seen,
        "last_seen": track.last_seen,
    }
    if e.county:
        county = _node(nodes, "county", e.county)
        if e.town:
            town = _node(nodes, "town", e.town)
            edges.append({"source": business, "target": town, "type": "located_in"})
            edges.append({"source": town, "target": county, "type": "in_county"})
        else:
            edges.append({"source": business, "target": county, "type": "located_in"})
    if e.category:
        edges.append({"source": business, "target": _node(nodes, "category", e.category), "type": "in_category"})
    if e.union:
        edges.append({"source": business, "target": _node(nodes, "union", e.union), "type": "represented_by"})
    for a in track.appearances:
        report = _node(nodes, "report", a.report.report_id, month=a.report.report_month)
        edge: dict[str, Any] = {
            "source": business, "target": report, "type": "listed_in", "section": a.entry.section.value
        }  # fmt: skip
        if a.entry.workers_affected:
            edge["workers_affected"] = a.entry.workers_affected
        jobs = [f.value for f in a.entry.facts_of("jobs_new") if f.value]
        if jobs:
            edge["jobs_new_max"] = max(jobs)
        edges.append(edge)


def graph(tracks: list[Track]) -> dict:
    """Build the knowledge graph.

    Args:
        tracks: Business tracks.

    Returns:
        {"format", "nodes", "edges"}, ready for `json.dumps`.
    """
    nodes: dict[str, dict] = {}
    edges: list[dict] = []
    for track in tracks:
        _business_edges(track, nodes, edges)
    unique_edges = list({json.dumps(e, sort_keys=True): e for e in edges}.values())
    return {"format": GRAPH_FORMAT, "nodes": list(nodes.values()), "edges": unique_edges}


def llms_txt(site: SiteInfo, reports: list[Report]) -> str:
    """Write the llms.txt index of data files.

    Args:
        site: Site locations.
        reports: Reports, oldest first.

    Returns:
        The file's text.
    """
    return render(
        "llms.txt",
        site_title=SITE_TITLE,
        site_description=SITE_DESCRIPTION,
        repo=site.repo,
        raw=f"https://raw.githubusercontent.com/{site.repo}/main",
        latest=reports[-1].report_id,
    )


def profile_slugs(tracks: list[Track]) -> dict[str, dict[str, str]]:
    """Map each report's entry keys to their business profile slug.

    Args:
        tracks: Business tracks.

    Returns:
        Report id to {entry key: slug}.
    """
    slugs: dict[str, dict[str, str]] = {}
    for track in tracks:
        for a in track.appearances:
            slugs.setdefault(a.report.report_id, {})[a.entry.key] = track.slug
    return slugs


def site_profile(track: Track, latest_report: str, repo: str, title: str = "", chart: ChartInfo | None = None) -> str:
    """A business profile as a site page, with links to its reports and every profile.

    Args:
        track: The business's entries.
        latest_report: Id of the newest report.
        repo: GitHub "owner/name", for the data file link.
        title: The page title (see `profile_titles`); the business's name when empty.
        chart: The timeline chart, if one was drawn.

    Returns:
        Markdown with front matter.
    """
    title = title or display_name(track.latest.business)
    top = " · ".join([
        "[All business profiles](./)",
        f"[This page as plain text](https://github.com/{repo}/blob/main/site/businesses/{track.slug}.md)",
    ])  # fmt: skip
    options = PageOptions(title=title, chart=chart, top=top, page_title=title.replace('"', "'"))
    return business_profile(track, latest_report, lambda ed: f"../reports/{ed.report_id}.html", options)


def site_index(tracks: list[Track], latest_report: str) -> str:
    """The site's list of every business profile.

    Args:
        tracks: Business tracks.
        latest_report: Id of the newest report.

    Returns:
        Markdown with front matter.
    """
    titles = profile_titles(tracks)
    businesses = [
        {
            "title": titles[t.slug],
            "slug": t.slug,
            "last_listed": "" if t.last_seen == latest_report else long_date(t.last_seen[:10]),
        }
        for t in sorted(tracks, key=lambda t: titles[t.slug].lower())
    ]
    return render("business/index.md", count=len(tracks), latest=long_date(latest_report[:10]), businesses=businesses)


def timeline_charts(
    tracks: list[Track], as_of: str
) -> Iterator[tuple[Track, alt.TopLevelMixin, ChartInfo, alt.TopLevelMixin]]:
    """Each business's timeline chart, its words, and the chart for its image.

    Args:
        tracks: Business tracks.
        as_of: The newest report's date, ISO.

    Yields:
        tuple[Track, alt.TopLevelMixin, ChartInfo, alt.TopLevelMixin]: The
        track, the website's chart, its words (named by slug, listing the
        timeline's sentences), and the image's chart.
    """
    from cbw.newsletter.timeline import business_chart

    titles = profile_titles(tracks)
    for track in tracks:
        rows = timeline_rows(track)
        chart, info, image = business_chart(rows, titles[track.slug], as_of)
        info.name = track.slug
        info.lines = [line for lines in timeline_groups(track, rows).values() for line in lines]
        yield track, chart, info, image


def write_timelines(folder: Path, tracks: list[Track], as_of: str) -> dict[str, ChartInfo]:
    """Write each business's timeline page and its image's spec, and remove charts of businesses gone from the data.

    The images themselves are drawn from the specs when the site is
    published (`python pipeline.py images`), so the repository does not keep
    a new copy of each image with every report.

    Args:
        folder: The business charts folder, `site/charts/businesses/`.
        tracks: Business tracks.
        as_of: The newest report's date, ISO.

    Returns:
        Each chart's words, by slug.
    """
    from cbw.charts import IMAGE_SPEC, save_image_spec, save_page

    charts = {}
    for track, chart, info, image in timeline_charts(tracks, as_of):
        # The same code draws every timeline, so the schema check is left to a test (`test_knowledge.py`).
        page = save_page(chart, info, folder, as_of, validate=False)
        charts[track.slug] = save_image_spec(image, page, folder, validate=False)
    keep = {f"{slug}{end}" for slug in charts for end in (".html", ".png", IMAGE_SPEC)}
    for stale in folder.glob("*.*"):
        if stale.name not in keep:
            stale.unlink()
    return charts


def write_knowledge(root: Path, site: SiteInfo, reports: list[Report]) -> list[Track]:
    """Write business profile pages, the graph, and llms.txt.

    Args:
        root: Repository root.
        site: Site locations.
        reports: Reports that passed the sanity checks, oldest first.

    Returns:
        The business tracks, for the newsletter.
    """
    tracks = track_businesses(reports)
    latest = reports[-1].report_id
    pages = root / "site" / "businesses"
    shutil.rmtree(pages, ignore_errors=True)
    pages.mkdir(parents=True)
    titles = profile_titles(tracks)
    charts = write_timelines(root / "site" / "charts" / BUSINESS_CHARTS, tracks, reports[-1].report_date)
    for track in tracks:
        page = site_profile(track, latest, site.repo, titles[track.slug], charts[track.slug])
        (pages / f"{track.slug}.md").write_text(page, encoding="utf-8")
    (pages / "index.md").write_text(site_index(tracks, latest), encoding="utf-8")
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / "graph.json").write_text(
        json.dumps(graph(tracks), indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (root / "site" / "llms.txt").write_text(llms_txt(site, reports), encoding="utf-8")
    return tracks
