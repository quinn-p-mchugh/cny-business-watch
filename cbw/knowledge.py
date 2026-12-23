"""Follow each company across editions and export what is known about it.

Three outputs, rebuilt from scratch on every build:

- `docs/companies/<slug>.md`: one profile per company, with every edition
  it appeared in and how its wording changed. These are the history an LLM
  (or a person) cannot get from any single PDF. The site shows them as
  pages; on GitHub they read as plain Markdown.
- `data/graph.json`: the same facts as nodes and edges (company, town,
  county, category, union, edition), in the plain node-link layout that
  graph tools such as NetworkX, Gephi, and Cytoscape read.
- `docs/llms.txt`: an index of the data files for AI tools, following the
  llms.txt convention (https://llmstxt.org).

Entries are linked from one edition to the next with `compare_editions`,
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

from cbw.changes import DONE_STAGES, change_text, largest_phrase, word_diff
from cbw.compare import compare_editions, same_text
from cbw.events import stage_label
from cbw.models import Edition, Entry, Section
from cbw.prose import (
    WARN_NOTE,
    bold_name,
    display_name,
    entry_anchor,
    linked,
    long_date,
    pay_phrase,
    readable_text,
    report_name,
)
from cbw.site import SITE_DESCRIPTION, SITE_TITLE, SiteInfo

if TYPE_CHECKING:
    import altair as alt

    from cbw.charts import ChartInfo

METADATA_PATH = Path(__file__).resolve().parents[1] / "config" / "business_metadata.toml"
"""What the maintainer writes about each business, by profile slug (see `business_metadata`)."""

GRAPH_FORMAT = "node-link"
"""The graph layout: {"nodes": [...], "edges": [...]}, one object per node and edge."""


@dataclass
class Appearance:
    """One edition's entry for a company.

    Attributes:
        edition: The edition.
        entry: The company's entry in it.
    """

    edition: Edition
    entry: Entry


@dataclass
class Track:
    """A company's entries across editions, oldest first.

    Attributes:
        slug: File-name-safe id, stable as long as the first key is.
        appearances: Its entries, one per edition it appeared in.
    """

    slug: str
    appearances: list[Appearance] = field(default_factory=list)

    @property
    def latest(self) -> Entry:
        """The most recent entry."""
        return self.appearances[-1].entry

    @property
    def first_seen(self) -> str:
        """Id of the first edition with the company."""
        return self.appearances[0].edition.edition_id

    @property
    def last_seen(self) -> str:
        """Id of the last edition with the company."""
        return self.appearances[-1].edition.edition_id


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
        key: The first entry key of the company.
        used: Slugs already taken; the new one is added.

    Returns:
        An empty track with its slug.
    """
    slug, n = slugify(key), 2
    while slug in used:
        slug, n = f"{slugify(key)}-{n}", n + 1
    used.add(slug)
    return Track(slug=slug)


def track_companies(editions: list[Edition]) -> list[Track]:
    """Link each edition's entries to the previous edition's.

    Args:
        editions: Editions, oldest first.

    Returns:
        One track per company, in order of first appearance.
    """
    tracks: list[Track] = []
    used: set[str] = set()
    by_key: dict[str, Track] = {}
    previous: Edition | None = None
    for edition in editions:
        matches = compare_editions(previous, edition).matches if previous else {}
        current: dict[str, Track] = {}
        for entry in edition.entries:
            old_key = matches.get(entry.key)
            track = by_key[old_key] if old_key else _new_track(entry.key, used)
            if not old_key:
                tracks.append(track)
            track.appearances.append(Appearance(edition, entry))
            current[entry.key] = track
        by_key, previous = current, edition
    return tracks


SECTION_PLAIN = {
    Section.EXPANSIONS: "openings and expansions",
    Section.LAYOFFS: "layoffs and closings",
    Section.LABOR_DISPUTES: "strikes and union activity",
}
"""The report's sections in plain words."""

Link = Callable[[Edition], str]
"""Returns the address of an edition's page, or "" for no link."""


def edition_heading(edition: Edition) -> str:
    """A report's name in words, such as "Report of November 23, 2026".

    Args:
        edition: An edition.

    Returns:
        The heading text.
    """
    return report_name(edition)


def _entry_link(link: Link, appearance: Appearance) -> str:
    """The address of a company's own line in a report page, or "".

    Args:
        link: Address of each edition's page.
        appearance: The company in one report.

    Returns:
        The address with the entry's anchor.
    """
    url = link(appearance.edition)
    return f"{url}#{entry_anchor(appearance.entry)}" if url else ""


def change_line(before: Appearance, now: Appearance, link: Link) -> str:
    """One sentence on what changed in a report, compared with the report before it, naming that report.

    The latest entry and each heading in the history use it, so the two
    always agree.

    Args:
        before: The business in the previous report that listed it.
        now: The business in the report described.
        link: Address of each edition's page.

    Returns:
        The sentence, such as "Changed since the report of January 22, 2025:
        stage changed from planned to opened."
    """
    report = linked(f"report of {long_date(before.edition.edition_date)}", _entry_link(link, before))
    if same_text(before.entry.text, now.entry.text):
        return f"No change from the {report}."
    return f"**Changed since the {report}:** {change_summary(before.entry, now.entry)}"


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
    moved = "" if before.section is now.section else f"Moved to {SECTION_PLAIN[now.section]}. "
    return moved + (change_text(before, now) or "Only the wording changed. No dates, figures, or stages changed.")


def latest_entry(track: Track, latest_edition: str, link: Link) -> list[str]:
    """The company's latest entry, word for word, with which report it is from and what changed in it.

    Args:
        track: The company's entries.
        latest_edition: Id of the newest edition.
        link: Address of each edition's page.

    Returns:
        Markdown lines.
    """
    last = track.appearances[-1]
    report = linked(f"report of {long_date(last.edition.edition_date)}", _entry_link(link, last))
    if track.last_seen == latest_edition:
        source = f"*From the state Department of Labor's {report}, the latest.*"
    else:
        source = f"*From the state Department of Labor's {report}. Later reports no longer list it.*"
    change = [change_line(track.appearances[-2], last, link), ""] if len(track.appearances) > 1 else []
    quote = bold_name(readable_text(last.entry.text, last.entry), last.entry)
    return ["## Latest entry", "", source, "", *change, f"> {quote}", ""]


def _history_entry(before: Appearance | None, now: Appearance, link: Link) -> list[str]:
    """One report in a business's history: its full text, or what changed in a sentence and then word by word.

    Args:
        before: The business in the previous report that listed it, or None for its first report.
        now: The business in this report.
        link: Address of each edition's page.

    Returns:
        Markdown lines, under the report's heading.
    """
    e = now.entry
    url = _entry_link(link, now)
    heading = edition_heading(now.edition)
    lines = [f"### [{heading}]({url})" if url else f"### {heading}", ""]
    text = readable_text(e.text, e)
    if before is None:
        return [*lines, f"Listed under {SECTION_PLAIN[e.section]}.", "", f"> {text}", ""]
    lines += [change_summary(before.entry, e), ""]
    if same_text(before.entry.text, e.text):
        return lines
    return [*lines, f"> {word_diff(readable_text(before.entry.text, before.entry), text)}", ""]


def history(track: Track, link: Link) -> list[str]:
    """Each report that lists the company, newest first, with its text or what changed.

    Args:
        track: The company's entries.
        link: Address of each edition's page.

    Returns:
        Markdown lines, one heading and paragraph per report.
    """
    found = track.appearances
    lines: list[str] = []
    for i in reversed(range(len(found))):
        lines += _history_entry(found[i - 1] if i else None, found[i], link)
    return lines


def _listed(track: Track) -> str:
    """Which reports list the company: how many, and the first and last.

    Args:
        track: The company's entries.

    Returns:
        A phrase, such as "4 reports, December 19, 2024 to December 14, 2026".
    """
    first, last = long_date(track.first_seen[:10]), long_date(track.last_seen[:10])
    count = len(track.appearances)
    return f"{count} reports, {first} to {last}" if count > 1 else f"1 report, {first}"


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


def _now(track: Track, latest_edition: str) -> str:
    """Where a business stands: its stage, and its next date while that date is still ahead.

    Args:
        track: The business's entries.
        latest_edition: Id of the newest edition.

    Returns:
        A phrase, such as "Opening soon, expected in 2030".
    """
    last = track.appearances[-1]
    if track.last_seen != latest_edition:
        name = report_name(last.edition)
        return f"No longer on the state's list. Last listed in the {name[0].lower()}{name[1:]}"
    e = last.entry
    now = stage_label(e.stage) or "Listed"
    if e.expected_when and e.stage not in DONE_STAGES and e.expected_date >= last.edition.edition_date:
        now += f", expected {e.expected_when}"
    return now


SECTION_LANES = {section: words.capitalize() for section, words in SECTION_PLAIN.items()}
"""Row group titles on a business timeline: the report's section."""


def timeline_rows(track: Track) -> list[dict]:
    """A business's timeline rows, as its chart draws them (`cbw.newsletter.timeline.business_rows`).

    Args:
        track: The business's entries.

    Returns:
        The rows.
    """
    from cbw.newsletter.timeline import business_rows  # it imports this module, and Altair, which is slow to load

    return business_rows(track, SECTION_LANES)


def _timeline_line(row: dict, entry: Entry) -> str:
    """One change on a business's timeline as a sentence: the date first, then what happened.

    Args:
        row: A main row from `timeline_rows`.
        entry: The entry it comes from.

    Returns:
        The sentence, such as "In 2030: Opening soon, $100 billion over 20
        years, 9,000 direct jobs. Earlier dates: in 2025 (report of December
        19, 2024)."
    """
    figures = _figures(entry)
    line = f"{row['date']}: {row['what']}{f', {figures}' if figures else ''}."
    moves = row.get("moves", [])
    if moves:
        line += " Earlier dates: " + "; ".join(f"{was} (report of {report})" for was, report in moves) + "."
    return line


def timeline_groups(track: Track, rows: list[dict]) -> dict[str, list[str]]:
    """A business's timeline as sentences grouped by year, newest first: the chart's text version.

    Args:
        track: The business's entries.
        rows: Its rows from `timeline_rows`.

    Returns:
        Year to sentences, newest first in both.
    """
    entries = {a.edition.edition_id: a.entry for a in track.appearances}
    groups: dict[str, list[str]] = {}
    for row in sorted((r for r in rows if not r.get("segment")), key=lambda r: r["end"], reverse=True):
        groups.setdefault(row["end"][:4], []).append(_timeline_line(row, entries[row["report"]]))
    return groups


def timeline(track: Track, chart: ChartInfo | None) -> list[str]:
    """The timeline section: the chart, with its list folded under it, or the list alone when there is no chart.

    Args:
        track: The business's entries.
        chart: Its chart, or None.

    Returns:
        Markdown lines.
    """
    groups = timeline_groups(track, timeline_rows(track))
    if chart is not None:
        from cbw.charts import chart_embed

        return ["## Timeline", "", *chart_embed(chart, BUSINESS_CHARTS, groups)]
    lines = ["## Timeline", ""]
    for year, found in groups.items():
        lines += [f"- **{year}**", *(f"  - {line}" for line in found)]
    return [*lines, ""]


BUSINESS_CHARTS = "companies"
"""The folder under `docs/charts/` holding each business's timeline chart."""


@cache
def business_metadata(path: Path = METADATA_PATH) -> dict[str, dict[str, str]]:
    """What the maintainer wrote about each business, by profile slug: a description and its source.

    Args:
        path: The TOML file.

    Returns:
        Slug to fields.
    """
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def description(slug: str) -> list[str]:
    """The business's description line, with a link to where it comes from, if the maintainer wrote one.

    Args:
        slug: The profile's slug.

    Returns:
        Markdown lines, or none.
    """
    found = business_metadata().get(slug, {})
    if not found.get("description"):
        return []
    source = f" ([source]({found['source']}))" if found.get("source") else ""
    return [f"**Description:** {found['description']}{source}", ""]


def profile_titles(tracks: list[Track]) -> dict[str, str]:
    """Name each profile, adding the place when several share a name.

    Two Starbucks become "Starbucks, North Syracuse" and "Starbucks,
    Camillus". If the town is shared too, the street address is added.

    Args:
        tracks: Company tracks.

    Returns:
        Slug to title.
    """

    def where(t: Track, detail: int) -> str:
        """Where a company is, in more detail at each level.

        Args:
            t: The company's track.
            detail: 1 for the town (or county), 2 to add the street address.

        Returns:
            The place, or "".
        """
        e = t.latest
        parts = [e.town or (f"{e.county} County" if e.county else "")]
        if detail > 1:
            parts.append(e.addresses[0] if e.addresses else "")
        return ", ".join(x for x in parts if x)

    titles = {t.slug: display_name(t.latest.company) for t in tracks}
    for detail in (1, 2):
        counts: dict[str, int] = {}
        for title in titles.values():
            counts[title] = counts.get(title, 0) + 1
        for t in tracks:
            base = display_name(t.latest.company)
            if counts[titles[t.slug]] > 1 and where(t, detail):
                titles[t.slug] = f"{base}, {where(t, detail)}"
    return titles


def key_facts(track: Track, latest_edition: str) -> list[str]:
    """Where the business stands, what it is, where it is, and which reports list it.

    Args:
        track: The company's entries.
        latest_edition: Id of the newest edition.

    Returns:
        Markdown lines.
    """
    e = track.latest
    where = ", ".join(x for x in (e.town, f"{e.county} County" if e.county else "") if x)
    details = [
        ("Status", _now(track, latest_edition)),
        ("Industry", e.category),
        ("Where", where),
        ("Address", "; ".join(e.addresses)),
        ("Listed in", _listed(track)),
        ("WARN notice filed", f"yes ({WARN_NOTE})" if e.warn_notice else ""),
    ]
    return ["## Key facts", "", *[f"- **{name}:** {value}" for name, value in details if value], ""]


def company_profile(
    track: Track,
    latest_edition: str,
    link: Link = lambda _: "",
    title: str = "",
    chart: ChartInfo | None = None,
    top: str = "",
) -> str:
    """Write one company's profile in plain words.

    The order: description, key facts, the latest entry (what is true now),
    the timeline, then every report's entry, newest first.

    Args:
        track: The company's entries.
        latest_edition: Id of the newest edition, to say whether the
            company is still listed.
        link: Address of each edition's page, for the history headings.
        title: The page heading; the company's name when empty.
        chart: The timeline chart; without one, the timeline is a list.
        top: A line of links to print under the heading, or "".

    Returns:
        Markdown.
    """
    e = track.latest
    lines = [f"# {title or display_name(e.company)}", "", *([top, ""] if top else [])]
    lines += description(track.slug)
    lines += key_facts(track, latest_edition)
    lines += latest_entry(track, latest_edition, link)
    lines += timeline(track, chart)
    if len(track.appearances) > 1:
        lines += ["## History", "", *history(track, link)]
    else:
        url = _entry_link(link, track.appearances[0])
        heading = edition_heading(track.appearances[0].edition)
        name = "t" + heading[1:]  # "the November 2026 report (...)", keeping the month's capital
        lines += [f"Listed only in [{name}]({url})." if url else f"Listed only in {name}.", ""]
    lines += [
        "Source: the New York State Department of Labor's report on Central New York employers "
        "(Expansions, Contractions and Labor Disputes).",
        "",
    ]
    return "\n".join(lines)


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


def _company_edges(track: Track, nodes: dict[str, dict], edges: list[dict]) -> None:
    """Add a company's node and its edges to places, category, union, and editions.

    Args:
        track: The company's entries.
        nodes: Nodes by id; updated in place.
        edges: Edges; updated in place.
    """
    e = track.latest
    company = f"company:{track.slug}"
    nodes[company] = {
        "id": company,
        "type": "company",
        "label": e.company,
        "profile": f"docs/companies/{track.slug}.md",
        "first_seen": track.first_seen,
        "last_seen": track.last_seen,
    }
    if e.county:
        county = _node(nodes, "county", e.county)
        if e.town:
            town = _node(nodes, "town", e.town)
            edges.append({"source": company, "target": town, "type": "located_in"})
            edges.append({"source": town, "target": county, "type": "in_county"})
        else:
            edges.append({"source": company, "target": county, "type": "located_in"})
    if e.category:
        edges.append({"source": company, "target": _node(nodes, "category", e.category), "type": "in_category"})
    if e.union:
        edges.append({"source": company, "target": _node(nodes, "union", e.union), "type": "represented_by"})
    for a in track.appearances:
        edition = _node(nodes, "edition", a.edition.edition_id, month=a.edition.edition_month)
        edge: dict[str, Any] = {
            "source": company, "target": edition, "type": "listed_in", "section": a.entry.section.value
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
        tracks: Company tracks.

    Returns:
        {"format", "nodes", "edges"}, ready for `json.dumps`.
    """
    nodes: dict[str, dict] = {}
    edges: list[dict] = []
    for track in tracks:
        _company_edges(track, nodes, edges)
    unique_edges = list({json.dumps(e, sort_keys=True): e for e in edges}.values())
    return {"format": GRAPH_FORMAT, "nodes": list(nodes.values()), "edges": unique_edges}


def llms_txt(site: SiteInfo, editions: list[Edition]) -> str:
    """Write the llms.txt index of data files.

    Args:
        site: Site locations.
        editions: Editions, oldest first.

    Returns:
        The file's text.
    """
    raw = f"https://raw.githubusercontent.com/{site.repo}/main"
    latest = editions[-1].edition_id
    lines = [
        f"# {SITE_TITLE}",
        "",
        f"> {SITE_DESCRIPTION} Figures are pulled from DOL's wording by pattern matching; "
        "check the original PDF before relying on one.",
        "",
        "## Data",
        "",
        f"- [Latest edition, parsed]({raw}/data/editions/{latest}.json): every entry with company, section, "
        "town, county, addresses, category, and classified figures (jobs, money, wages, area).",
        f"- [Latest report]({raw}/docs/editions/{latest}.md): what changed since the previous edition.",
        f"- [Company profiles]({raw}/docs/companies/index.md): one Markdown file per company with its history "
        "across editions.",
        f"- [Knowledge graph]({raw}/data/graph.json): companies, towns, counties, categories, unions, and "
        "editions as nodes and edges.",
        f"- [All entries]({raw}/docs/data/entries.csv): one row per company ever listed.",
        "",
        "## Optional",
        "",
        f"- [Field definitions]({raw}/docs/DATA.md)",
        f"- [Source code](https://github.com/{site.repo})",
        "",
    ]
    return "\n".join(lines)


def profile_slugs(tracks: list[Track]) -> dict[str, dict[str, str]]:
    """Map each edition's entry keys to their company profile slug.

    Args:
        tracks: Company tracks.

    Returns:
        Edition id to {entry key: slug}.
    """
    slugs: dict[str, dict[str, str]] = {}
    for track in tracks:
        for a in track.appearances:
            slugs.setdefault(a.edition.edition_id, {})[a.entry.key] = track.slug
    return slugs


def site_profile(track: Track, latest_edition: str, repo: str, title: str = "", chart: ChartInfo | None = None) -> str:
    """A company profile as a site page, with links to its editions and every profile.

    Args:
        track: The company's entries.
        latest_edition: Id of the newest edition.
        repo: GitHub "owner/name", for the data file link.
        title: The page title (see `profile_titles`); the company's name when empty.
        chart: The timeline chart, if one was drawn.

    Returns:
        Markdown with front matter.
    """
    title = title or display_name(track.latest.company)
    top = " · ".join([
        "[All business profiles](./)",
        f"[This page as plain text](https://github.com/{repo}/blob/main/docs/companies/{track.slug}.md)",
    ])  # fmt: skip
    body = company_profile(track, latest_edition, lambda ed: f"../editions/{ed.edition_id}.html", title, chart, top)
    title = title.replace('"', "'")
    return f'---\ntitle: "{title}"\n---\n\n{body}'


def site_index(tracks: list[Track], latest_edition: str) -> str:
    """The site's list of every company profile.

    Args:
        tracks: Company tracks.
        latest_edition: Id of the newest edition.

    Returns:
        Markdown with front matter.
    """
    lines = ["---", 'title: "Company profiles"', "---", "", "# Company profiles", "",
             f"Every business the reports have listed, {len(tracks)} in all. Each page tells what the reports "
             "say about it and how that changed from one report to the next. Businesses no longer in the "
             f"latest report ({long_date(latest_edition[:10])}) show when they were last listed.",
             ""]  # fmt: skip
    titles = profile_titles(tracks)
    for track in sorted(tracks, key=lambda t: titles[t.slug].lower()):
        marker = "" if track.last_seen == latest_edition else f" (last listed {long_date(track.last_seen[:10])})"
        lines.append(f"- [{titles[track.slug]}]({track.slug}.html){marker}")
    return "\n".join([*lines, "", "[Back to the home page](../)", ""])


def timeline_charts(
    tracks: list[Track], as_of: str
) -> Iterator[tuple[Track, alt.TopLevelMixin, ChartInfo, alt.TopLevelMixin]]:
    """Each business's timeline chart, its words, and the chart for its image.

    Args:
        tracks: Company tracks.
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
        folder: The business charts folder, `docs/charts/companies/`.
        tracks: Company tracks.
        as_of: The newest report's date, ISO.

    Returns:
        Each chart's words, by slug.
    """
    from cbw.charts import IMAGE_SPEC, save_image_spec, save_page

    charts = {}
    for track, chart, info, image in timeline_charts(tracks, as_of):
        charts[track.slug] = save_image_spec(image, save_page(chart, info, folder, as_of), folder)
    keep = {f"{slug}{end}" for slug in charts for end in (".html", ".png", IMAGE_SPEC)}
    for stale in folder.glob("*.*"):
        if stale.name not in keep:
            stale.unlink()
    return charts


def write_knowledge(root: Path, site: SiteInfo, editions: list[Edition]) -> list[Track]:
    """Write company profile pages, the graph, and llms.txt.

    Args:
        root: Repository root.
        site: Site locations.
        editions: Editions that passed the sanity checks, oldest first.

    Returns:
        The company tracks, for the newsletter.
    """
    tracks = track_companies(editions)
    latest = editions[-1].edition_id
    pages = root / "docs" / "companies"
    shutil.rmtree(pages, ignore_errors=True)
    pages.mkdir(parents=True)
    titles = profile_titles(tracks)
    charts = write_timelines(root / "docs" / "charts" / BUSINESS_CHARTS, tracks, editions[-1].edition_date)
    for track in tracks:
        page = site_profile(track, latest, site.repo, titles[track.slug], charts[track.slug])
        (pages / f"{track.slug}.md").write_text(page, encoding="utf-8")
    (pages / "index.md").write_text(site_index(tracks, latest), encoding="utf-8")
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / "graph.json").write_text(
        json.dumps(graph(tracks), indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (root / "docs" / "llms.txt").write_text(llms_txt(site, editions), encoding="utf-8")
    return tracks
