"""Accessible charts for each edition, as PNG for the newsletter and HTML for the site.

Charts are built with Altair (Vega-Lite). PNGs are rendered by vl-convert,
a self-contained package, so no browser is needed. Every chart is written
for every edition; `newsletter.toml` picks which go in the draft, and the
rest are offered in the draft issue to paste in by hand.

Accessibility rules every chart follows:

- Openings and closings sit in separate panels or rows and carry text
  labels, so color is never the only cue.
- Every bar or point is labeled in dark text; the orange fill is below 3:1
  contrast on white, so labels are required, not decoration.
- Colors are a colorblind-safe pair (checked with a palette validator:
  worst colorblind difference 26.6, well above the 8 target).
- Text is large (14px labels, 18px titles at phone width) on a solid white
  background, so images stay readable in dark-mode email.
- Each mark has its own screen-reader label; label text is hidden from
  screen readers so values are not read twice.
- Each chart has a takeaway title, alt text listing every value, and its
  numbers as plain sentences for the newsletter and the site.
- No dual axes, pies, stacked bars, or rainbow scales.

Honest-scale rules for jobs figures:

- Only entries whose latest mentioned year is recent count toward jobs
  totals, so old news DOL still carries (a 2022 hiring item) does not
  inflate them.
- Projects above `megaproject_jobs` are left out of jobs bars and named in
  the subtitle, so one project does not flatten every other bar.
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlencode

import altair as alt
import vl_convert as vlc

from cbw.compare import Comparison
from cbw.dates import latest_year
from cbw.models import Edition, Entry, Section
from cbw.prose import display_name, long_date, short_months

OPENINGS_COLOR = "#257de0"
"""Blue, categorical slot 1. 3.9:1 on white."""

CLOSINGS_COLOR = "#e5652a"
"""Orange, categorical slot 2. 3.4:1 on white, above the 3:1 WCAG 1.4.11 asks of chart marks."""

INK = "#191919"
SECONDARY_INK = "#555555"
"""Axis and subtitle text; 7.5:1 on white."""

MOVED_COLOR = SECONDARY_INK
"""A moved date's old position and its arrow: gray, so it reads as context, and 7.5:1 on white."""

ARROW_OFFSET = -11
"""How far above a row's center, in pixels, the arrow from an old date to the new one runs, clear of the bar."""

BASELINE = "#c2c2c2"
SURFACE = "#ffffff"
FONT = "system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif"

WIDTH = 560
"""Chart width in CSS pixels; fits a phone screen and Substack's column."""

LABEL_WIDTH = 210
"""Room for row labels at the left."""

PNG_SCALE = 2
"""PNG pixel density, for sharp images on high-resolution screens."""

ROW_HEIGHT = 30
NAME_WEIGHT: Literal["bold"] = "bold"
"""Weight of a calendar row's name. Its town, in parentheses after it, is set back to normal (`plain_towns`)."""

TOWN_IN_LABEL = re.compile(r"^(.*\S) (\([^()]*\))$")
"""A bold axis label's name and its town in parentheses, as in "Aquarium (Syracuse)"."""

NAME_LIMIT = 320
"""Widest a calendar row's name may be, in pixels: room for a shortened name and its town, so Vega-Lite
never cuts the town off (and the label still matches its link)."""
MAX_ROWS = 12
"""Most rows in one chart; the rest fold into "Everything else" or are left out."""


@dataclass
class ChartInfo:
    """One rendered chart and its words.

    Attributes:
        name: File stem and the name used in `newsletter.toml`, such as "sectors".
        title: Takeaway title shown above the chart.
        alt: Full description: what the chart is and every value in it.
            Used where the numbers are not printed next to the chart.
        lines: The same data as plain sentences, for readers who skip images.
        audience: Who the chart is mainly for, shown in the draft's gallery.
        files: Paths of the written files by extension ("png", "html").
        spec: The Vega-Lite spec, as written into the HTML page.
        notes: Markdown lines to print under the chart wherever it appears,
            such as calendar items later than the dates it shows.
        fluid: On the website, size the chart to the window's width (less
            `FLUID_MARGIN` on each side and room for its labels) instead of
            its fixed width.
    """

    name: str
    title: str
    alt: str
    lines: list[str]
    audience: str = ""
    files: dict[str, Path] = field(default_factory=dict)
    spec: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    fluid: bool = False


@dataclass(frozen=True)
class ChartContext:
    """Everything the charts are built from.

    Attributes:
        editions: Editions up to and including the one charted, oldest first.
        comparison: The charted edition compared with the one before it.
        megaproject_jobs: Jobs figures above this are left out of jobs bars.
        recent_years: Jobs figures count only if the entry mentions a year
            at least this recent relative to the edition's year (1 means
            this year or last year).
        upcoming_days: How far ahead the "coming up" timeline looks.
        profiles: Entry key to company profile slug, for drill-down links.
    """

    editions: list[Edition]
    comparison: Comparison
    megaproject_jobs: int = 5000
    recent_years: int = 1
    upcoming_days: int = 180
    profiles: dict[str, str] = field(default_factory=dict)

    def table_url(self, edition_id: str | None = None, **filters: str) -> str:
        """Link from a chart page to the employer table, filtered.

        Args:
            edition_id: Which edition's table; the charted one by default.
            **filters: Table filters by name (kind, category, county, town,
                stage, theme, status, q, sort). Empty values are left out.

        Returns:
            A relative URL.
        """
        query = urlencode({k: v for k, v in filters.items() if v})
        return f"../../tables/{edition_id or self.edition.edition_id}.html" + (f"?{query}" if query else "")

    def profile_url(self, entry: Entry) -> str:
        """Link from a chart page to an employer's profile, or the table searched for it.

        Args:
            entry: An entry in the charted edition.

        Returns:
            A relative URL.
        """
        slug = self.profiles.get(entry.key)
        return f"../../companies/{slug}.html" if slug else self.table_url(q=entry.company)

    @property
    def edition(self) -> Edition:
        """The edition being charted."""
        return self.editions[-1]

    @property
    def today(self) -> date:
        """The edition's update date."""
        return date.fromisoformat(self.edition.edition_date)


# ---------------------------------------------------------------- helpers


LINE_SPACING = 1.5
"""Line height of multi-line chart text (subtitles, two-line date labels) as a multiple of its size.

WCAG 1.4.8 (AAA) asks for line spacing of at least space-and-a-half.
The gap between a chart's title and its subtitle is the same extra room
(`leading(14) - 14`), so the heading's lines are evenly spaced.
"""

SECTION_GAP = 36
"""Pixels between the calendar's groups, above each group's title.

Larger than the space below the title (its padding plus half a row,
about 22 pixels), so a title sits with the group it names, not the one
before it (Butterick, Practical Typography, "Space above and below").
"""

FIRST_SECTION_GAP = SECTION_GAP + 3
"""The title's offset above the calendar's first group: the same visible space as between groups.

The subtitle's last line leaves 3 pixels less room under its letters
than the date labels above the other group titles do (measured on the
rendered image), so its offset adds them back.
"""


def leading(size: int) -> int:
    """The line height for text of one size, at `LINE_SPACING`.

    Args:
        size: Font size in pixels.

    Returns:
        Line height in whole pixels.

    Examples:
        >>> leading(14)
        21
    """
    return round(size * LINE_SPACING)


def _theme() -> dict:
    """Vega-Lite config shared by every chart.

    Returns:
        The config, for `alt.Chart.configure`.
    """
    return {
        "background": SURFACE,
        "font": FONT,
        "padding": 12,
        "view": {"stroke": None},
        "title": {"fontSize": 20, "fontWeight": 600, "color": INK, "anchor": "start", "offset": 12,
                  "subtitleFontSize": 14, "subtitleColor": SECONDARY_INK, "subtitleLineHeight": leading(14),
                  "subtitlePadding": leading(14) - 14},
        "axis": {"labelFontSize": 14, "labelLineHeight": leading(14), "titleFontSize": 14, "labelColor": INK,
                 "titleColor": SECONDARY_INK,
                 "domainColor": BASELINE, "tickColor": BASELINE, "grid": False, "labelLimit": LABEL_WIDTH},
        "header": {"labelFontSize": 18, "labelFontWeight": 700, "labelColor": INK, "titleFontSize": 0},
        "text": {"fontSize": 14, "color": INK},
        "concat": {"spacing": 16},
    }  # fmt: skip


def plural(n: int, word: str) -> str:
    """Write a count with its noun: "1 opening", "2 openings".

    Args:
        n: The count.
        word: Singular noun.

    Returns:
        The phrase.

    Examples:
        >>> plural(1, "closing"), plural(0, "closing"), plural(2, "business")
        ('1 closing', '0 closings', '2 businesses')
    """
    if n == 1:
        return f"{n} {word}"
    return f"{n} {word}es" if word.endswith("s") else f"{n} {word}s"


NAME_CHARS = 30
"""Row labels longer than this are cut with an ellipsis."""


def _name(entry: Entry) -> str:
    """A company name in normal capitals, cut to fit a row label.

    Args:
        entry: An entry.

    Returns:
        The name, at most `NAME_CHARS` long.
    """
    name = display_name(entry.company)
    return name if len(name) <= NAME_CHARS else name[: NAME_CHARS - 3].rstrip(" ,") + "..."


def _business(entries: list[Entry]) -> list[Entry]:
    """Entries in the openings and closings sections.

    Args:
        entries: Entries.

    Returns:
        The entries, without labor disputes.
    """
    return [e for e in entries if e.section is not Section.LABOR_DISPUTES]


def is_recent(entry: Entry, edition_year: int, recent_years: int) -> bool:
    """Check whether an entry is current news rather than an old item still carried.

    Args:
        entry: An entry.
        edition_year: The edition's year.
        recent_years: How many years back still counts as recent.

    Returns:
        True if the entry mentions no year or a recent one.
    """
    year = latest_year(entry.text)
    return year is None or year >= edition_year - recent_years


def jobs_added(entry: Entry) -> int:
    """The largest new-jobs figure an entry states (largest, not total, to avoid double counting).

    Args:
        entry: An entry.

    Returns:
        The figure, or 0.
    """
    values = [f.value_max or f.value or 0 for f in entry.facts_of("jobs_new")]
    return int(max(values, default=0))


def jobs_lost(entry: Entry) -> int:
    """Workers affected by a layoff or closing, as stated.

    Args:
        entry: An entry.

    Returns:
        The figure, or 0.
    """
    if entry.workers_affected:
        return entry.workers_affected
    values = [f.value_max or f.value or 0 for f in entry.facts_of("jobs_lost")]
    return int(max(values, default=0))


@dataclass(frozen=True)
class JobsFilter:
    """Which entries' jobs figures count, and what was left out.

    Attributes:
        counted: Entries whose figures count.
        megaprojects: Entries left out for being above the size cap.
        old: Entries left out as old news.
    """

    counted: list[Entry]
    megaprojects: list[Entry]
    old: list[Entry]

    def note(self, cap: int) -> str:
        """One line on what was left out, for a subtitle.

        Args:
            cap: The size cap.

        Returns:
            The note, or "" if nothing was left out.
        """
        parts = []
        if self.megaprojects:
            names = ", ".join(display_name(e.company) for e in self.megaprojects)
            parts.append(f"projects over {cap:,} jobs ({names}) left out")
        if self.old:
            parts.append(f"{plural(len(self.old), 'older item')} left out")
        note = "; ".join(parts)
        return note[:1].upper() + note[1:]


def filter_jobs(ctx: ChartContext, entries: list[Entry]) -> JobsFilter:
    """Split entries into those whose jobs figures count and those left out.

    Args:
        ctx: Chart context.
        entries: Entries to filter.

    Returns:
        The split.
    """
    year = ctx.today.year
    old = [e for e in entries if not is_recent(e, year, ctx.recent_years) and (jobs_added(e) or jobs_lost(e))]
    big = [e for e in entries if e not in old and jobs_added(e) > ctx.megaproject_jobs]
    counted = [e for e in entries if e not in old and e not in big]
    return JobsFilter(counted, big, old)


def _info(name: str, title: str, subtitle: str, lines: list[str], audience: str, form: str) -> ChartInfo:
    """Build a chart's words: alt text from its form, subtitle, and lines.

    Args:
        name: The chart's name.
        title: Its title.
        subtitle: Its subtitle; the first line is used.
        lines: Its numbers as sentences.
        audience: Who it is mainly for.
        form: What kind of chart it is, such as "Bar chart".

    Returns:
        The chart's words.
    """
    first_line = subtitle.split("\n")[0].rstrip(".")
    first_line = first_line[:1].lower() + first_line[1:]  # keep month and place names capitalized
    alt_text = f"{form}: {first_line}. " + " ".join(lines)
    return ChartInfo(name, title, alt_text, lines, audience)


# ----------------------------------------------------------------- charts


def _moved_key(before: str, shape: str) -> str:
    """The key line for moved dates.

    Args:
        before: The previous report's date in words, or "" when the old
            dates come from several reports (a business's timeline).
        shape: What the old date is drawn as: "circle", or "outline" for the calendar's bars and dots.

    Returns:
        The line, such as "Gray dashed circle and arrow: the date in the report
        of Jan 22, 2025, and where it moved."
    """
    if not before:
        return f"Gray dashed {shape} and arrow: a date an earlier report gave, and where it moved."
    return f"Gray dashed {shape} and arrow: the date in the report of {short_months(before)}, and where it moved."


def _move_arrow(moved: alt.Chart, was: str, now: str, clip: dict[str, Any]) -> list[alt.Chart]:
    """An arrow from a moved date's old position to its new one, just above the row.

    Args:
        moved: The moved rows, with their row position, link, and tooltip encoded.
        was: Field holding the old date.
        now: Field holding the new date.
        clip: Extra mark properties, to hide marks outside the dates shown.

    Returns:
        The line and its arrowhead, as layers.
    """
    paint = {"fill": alt.value(MOVED_COLOR), "stroke": alt.value(MOVED_COLOR)}
    line = moved.mark_rule(strokeWidth=1.5, yOffset=ARROW_OFFSET, aria=False, **clip).encode(
        x=alt.X(f"{was}:T", title=None), x2=f"{now}:T", **paint
    )
    head = moved.mark_point(filled=True, size=50, opacity=1, yOffset=ARROW_OFFSET, aria=False, **clip).encode(
        x=alt.X(f"{now}:T", title=None),
        shape=alt.condition(f"datum.{now} < datum.{was}", alt.value("triangle-left"), alt.value("triangle-right")),
        **paint,
    )
    return [line, head]


TODAY_COLOR = "#767676"
"""Mid gray: 4.5:1 on white for the label, light enough that the line does not hide text it crosses."""

REPORTED_KEY = "Rings: no date given; placed on the date of the report that gave the news."
"""The key line for a business timeline's report-dated items."""


def _employer_bars(
    ctx: ChartContext, entries: list[Entry], value: Callable[[Entry], int], noun: str, color: str, heading: str
) -> alt.Chart:
    """One panel of labeled bars, one per employer, each linked to its profile.

    Args:
        ctx: Chart context, for profile links.
        entries: Employers, in display order.
        value: Each employer's figure.
        noun: What the figure counts, such as "new job".
        color: Bar color.
        heading: The panel's title.

    Returns:
        The panel.
    """
    rows: list[dict[str, Any]] = [
        {"label": _name(e), "value": value(e), "text": f"{value(e):,}", "href": ctx.profile_url(e),
         "description": f"{display_name(e.company)}: {plural(value(e), noun)}"} for e in entries
    ]  # fmt: skip
    base = alt.Chart(alt.Data(values=rows), title=alt.TitleParams(heading, fontSize=15, anchor="start"))
    y = alt.Y("label:N", sort=[r["label"] for r in rows], title=None)
    x = alt.X("value:Q", title=None, axis=None, scale=alt.Scale(domainMin=0))
    bars = base.mark_bar(height=18, cornerRadiusEnd=4, color=color, cursor="pointer").encode(
        href=alt.Href("href:N"), y=y, x=x, description=alt.Description("description:N"), tooltip=["label:N", "text:N"]
    )
    text = base.mark_text(align="left", dx=6, fontSize=14, color=INK, aria=False).encode(y=y, x=x, text="text:N")
    return (bars + text).properties(width=WIDTH - LABEL_WIDTH, height=ROW_HEIGHT * max(len(rows), 1))


def employers_chart(ctx: ChartContext) -> tuple[alt.TopLevelMixin, ChartInfo] | None:
    """The employers adding and cutting the most jobs, as stated.

    Args:
        ctx: Chart context.

    Returns:
        The chart and its words, or None if no entry states a figure.
    """
    jobs = filter_jobs(ctx, _business(ctx.edition.entries))
    adding = sorted((e for e in jobs.counted if jobs_added(e)), key=jobs_added, reverse=True)[: MAX_ROWS // 2 + 2]
    cutting = sorted(
        (e for e in jobs.counted if e.section is Section.LAYOFFS and jobs_lost(e)), key=jobs_lost, reverse=True
    )[: MAX_ROWS // 2 + 2]
    if not adding and not cutting:
        return None

    parts = []
    if adding:
        parts.append(_employer_bars(ctx, adding, jobs_added, "new job", OPENINGS_COLOR, "Adding the most jobs"))
    if cutting:
        parts.append(_employer_bars(ctx, cutting, jobs_lost, "lost job", CLOSINGS_COLOR, "Cutting the most jobs"))
    note = jobs.note(ctx.megaproject_jobs)
    title = "The biggest moves, by jobs added or cut"
    subtitle = "The largest jobs figure the report gives for each business" + (f"\n{note}." if note else "")
    chart = (
        alt.vconcat(*parts)
        .properties(title=alt.TitleParams(title, subtitle=short_months(subtitle).split("\n")))
        .configure(**_theme())
    )
    lines = [f"Adding: {display_name(e.company)}, {jobs_added(e):,}." for e in adding]
    lines += [f"Cutting: {display_name(e.company)}, {jobs_lost(e):,}." for e in cutting]
    if note:
        lines.append(note + ".")
    info = _info("employers", title, subtitle, lines, "Job seekers, recruiters", "Bar charts")
    return chart, info


LANE_COLORS = ("#6f42c1", OPENINGS_COLOR, CLOSINGS_COLOR, "#2e7d32", SECONDARY_INK, "#8a6d00", "#0b7285", "#b5179e")
"""Colors for the calendar's rows of business, in order. Each row is also titled, so color is never the only cue."""

PAST_FADE = 0.5
"""How far toward white a past item's fill is mixed (0 none, 1 white), as calendars dim past events.

Its outline keeps the full color, so the mark stays as easy to see as
before; only the inside fades. Opaque, so overlapping marks do not darken.
"""


def fade(color: str, amount: float = PAST_FADE) -> str:
    """A hex color mixed toward white.

    Args:
        color: A color as "#rrggbb".
        amount: The share of white, from 0 (unchanged) to 1 (white).

    Returns:
        The mixed color as "#rrggbb".

    Examples:
        >>> fade("#000000"), fade("#6f42c1", 0)
        ('#808080', '#6f42c1')
    """
    parts = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(c + (255 - c) * amount):02x}" for c in parts)


def calendar_chart(
    rows: list[dict], start: str, end: str, title: str, subtitle: str, interactive: bool = False
) -> tuple[alt.TopLevelMixin, ChartInfo]:
    """One calendar of dated items, in titled groups (job fairs, hiring, layoffs, projects), with a today line.

    A vague date ("spring 2027", "March 2027", "in 2025", "by the end of
    2026") is a bar from the first to the last day it could mean; an exact
    day is a dot. A date that moved since the previous report also has a
    gray dashed outline where it was, and an arrow to where it is now.
    Each item is labeled with its date in words and its status, so
    neither the bar nor the color carries meaning alone. Each group has
    its own date axis, so dates can be read anywhere on a long calendar.
    Bars, dots, and date labels link to the company's page, and on the
    website so do the names.

    Args:
        rows: One dict per item: "lane", "label" (unique), "start" and
            "end" (ISO), "exact" (a single known day), "when" (the date in
            words), "status" ("" or words such as "new"), "href" (a link,
            or ""), and "description" (a sentence); a moved date adds
            "ghost", "was_start", "was_end", "was_exact", and "was_report"
            (see `cbw.newsletter.timeline.with_move`). A row with
            "segment" draws only an earlier move of the row with its label
            (a business's timeline, where a date moved more than once). A
            row with "reported" gives no date of its own and sits on its
            report's date, drawn as a ring. Rows are drawn in the order given.
        start: First day shown when the chart opens, ISO.
        end: Last day shown when the chart opens, ISO.
        title: Takeaway title.
        subtitle: What is shown.
        interactive: Let readers drag the dates sideways and zoom with the
            scroll wheel or a pinch (the website's version). Marks outside
            the dates shown are hidden.

    Returns:
        The chart and its words.
    """
    lanes = list(dict.fromkeys(r["lane"] for r in rows))
    data = [{**r, "order": n, "text": short_months(r["when"]) + (f" · {r['status']}" if r["status"] else "")}
            for n, r in enumerate(rows)]  # fmt: skip
    layers = _calendar_layers(lanes, start, end, interactive)
    if interactive:
        layers = layers.add_params(alt.selection_interval(bind="scales", encodings=["x"], name="move"))
    reports = list(dict.fromkeys(r["was_report"] for r in rows if r.get("ghost")))
    key = [_calendar_key(interactive)]
    if reports:
        key.append(_moved_key(reports[0] if len(reports) == 1 else "", "outline"))
    if any(r.get("reported") for r in rows):
        key.append(REPORTED_KEY)
    header = alt.Header(title=None, labelOrient="top", labelAnchor="start", labelAngle=0, labelFontSize=18,
                        labelFontWeight=700, labelPadding=6)  # fmt: skip
    chart = (
        layers.facet(row=alt.Row("lane:N", sort=lanes, header=header), data=alt.Data(values=data),
                     spacing=SECTION_GAP)
        .resolve_scale(y="independent")
        .resolve_axis(x="independent")
        .properties(title=alt.TitleParams(title, subtitle=[short_months(subtitle), *key], offset=FIRST_SECTION_GAP))
        .configure(**_theme())
    )  # fmt: skip
    lines = [f"{r['lane']}: {r['description']}" for r in rows if not r.get("segment")]
    info = _info("calendar", title, subtitle, lines, "Everyone", "Calendar")
    info.fluid = interactive
    return chart, info


def _calendar_layers(lanes: list[str], start: str, end: str, interactive: bool) -> alt.LayerChart | alt.FacetChart:
    """The calendar's layers for one group: today line, bars, dots, and date labels; names are the axis labels.

    Every mark but the today line links to its company and shows its
    sentence on hover; the page links the names (see `chart_page`). The tooltip also keeps the marks clickable when
    the chart can be dragged: Vega-Lite otherwise leaves only the layer
    holding the drag setting interactive.

    Args:
        lanes: Group titles in order, for colors.
        start: First day shown when the chart opens, ISO.
        end: Last day shown when the chart opens, ISO.
        interactive: Whether the chart can be dragged and zoomed; marks
            outside the dates shown are then hidden.

    Returns:
        The layers, to facet by group.
    """
    scale = alt.Scale(domain=[start, end])
    x = alt.X("start:T", title=None, scale=scale, axis=_calendar_axis())
    names = alt.Axis(ticks=False, domain=False, labelPadding=8, labelFontSize=14, labelLimit=NAME_LIMIT,
                     labelFontWeight=NAME_WEIGHT)  # fmt: skip
    y = alt.Y("label:N", sort=alt.EncodingSortField("order"), title=None, axis=names)
    lane_scale = alt.Scale(domain=lanes, range=list(LANE_COLORS[: len(lanes)]))
    stroke = alt.Stroke("lane:N", scale=lane_scale, legend=None)
    # Past items (ended before today) are filled in a faded tint of their color, items still ahead in full.
    colors = LANE_COLORS[: len(lanes)]
    tones = alt.Scale(domain=[*lanes, *(f"{lane} (past)" for lane in lanes)], range=[*colors, *map(fade, colors)])
    fill = alt.Fill("tone:N", scale=tones, legend=None)
    base = (
        alt.Chart()
        .transform_calculate(tone="toDate(datum.end) < now() ? datum.lane + ' (past)' : datum.lane")
        .encode(
            y=y,
            stroke=stroke,
            fill=fill,
            href="href:N",
            tooltip=alt.Tooltip("description:N"),
            description=alt.Description("description:N"),
        )
    )
    clip: dict[str, Any] = {"clip": True} if interactive else {}
    own = base.transform_filter("!datum.segment")  # a segment row draws only its move
    span = (
        own.transform_filter("!datum.exact")
        .mark_bar(height=10, cornerRadius=5, strokeWidth=2, cursor="pointer", **clip)
        .encode(x=x, x2="end:T")
    )
    dot = own.transform_filter("datum.exact && !datum.reported").mark_point(
        filled=True, size=100, strokeWidth=2, opacity=1, cursor="pointer", **clip
    )
    ring = own.transform_filter("datum.reported").mark_point(
        filled=True, size=100, strokeWidth=2, opacity=1, cursor="pointer", **clip
    )
    ink = {"fill": alt.value(INK), "stroke": alt.value(None)}  # labels in plain dark text, whatever the date
    dates = own.mark_text(align="left", dx=9, fontSize=13, cursor="pointer", aria=False, **clip).encode(
        x=alt.X("end:T", scale=scale), text="text:N", **ink, **_in_view(interactive)
    )
    # One rule per group: the group's rows collapse to one before "today" is added.
    today = alt.Chart().transform_aggregate(rows="count()").transform_calculate(today="now()").mark_rule(
        color=TODAY_COLOR, strokeDash=[5, 4], strokeWidth=1.5, aria=False, **clip
    ).encode(x=alt.X("today:T", scale=scale))  # fmt: skip
    moves = _calendar_moves(base.transform_filter("datum.ghost"), scale, clip)
    hollow = ring.encode(x=x, fill=alt.value(SURFACE))
    return alt.layer(today, *moves, span, dot.encode(x=x), hollow, dates).properties(
        width=WIDTH - LABEL_WIDTH - 60, height=alt.Step(ROW_HEIGHT)
    )


def _calendar_moves(moved: alt.Chart, scale: alt.Scale, clip: dict[str, Any]) -> list[alt.Chart]:
    """The calendar's moved dates: a gray dashed outline where the date was, and an arrow to where it is.

    The outline is a bar or a dot, as the old date would have been drawn.
    It links to the company like the item's other marks, but is hidden
    from screen readers, since the item's sentence already says where its
    date was.

    Args:
        moved: The moved rows, with their row position, link, and tooltip encoded.
        scale: The date scale, so the outline lines up with the other marks.
        clip: Extra mark properties, to hide marks outside the dates shown.

    Returns:
        The layers, to draw under the item's own marks.
    """
    look = {"fill": alt.value(SURFACE), "stroke": alt.value(MOVED_COLOR)}
    x = alt.X("was_start:T", scale=scale, title=None)
    bar = (
        moved.transform_filter("!datum.was_exact")
        .mark_bar(height=10, cornerRadius=5, strokeWidth=1.5, strokeDash=[4, 3], cursor="pointer", aria=False, **clip)
        .encode(x=x, x2="was_end:T", **look)
    )
    dot = (
        moved.transform_filter("datum.was_exact")
        .mark_point(
            filled=True, size=100, strokeWidth=1.5, strokeDash=[2, 2], opacity=1, cursor="pointer", aria=False, **clip
        )
        .encode(x=x, **look)
    )
    return [bar, dot, *_move_arrow(moved, "was_end", "end", clip)]


def _in_view(interactive: bool) -> dict:
    """On the draggable calendar, hide a date label whose start is left of the dates in view.

    Such a label would show only its clipped tail (", 2026 · DeWitt").

    Args:
        interactive: Whether the chart can be dragged.

    Returns:
        Extra encodings for the date labels; none for the static image.
    """
    if not interactive:
        return {}
    return {"opacity": alt.condition("+toDate(datum.end) >= +domain('x')[0]", alt.value(1), alt.value(0))}


def _calendar_key(interactive: bool) -> str:
    """The calendar's second subtitle line: what the dashed line means, and on the website how to move.

    Args:
        interactive: True for the website's version.

    Returns:
        The line.
    """
    move = " Drag or scroll to see later dates." if interactive else ""
    return (
        "Dashed line: today. Faded marks have passed. Bars are seasons, months, "
        f"years, or deadlines; dots are exact days.{move}"
    )


def _calendar_axis() -> alt.Axis:
    """The calendar's date axis: month over year, so labels fit the narrow plot, with light grid lines.

    Returns:
        The axis.
    """
    return alt.Axis(
        labelExpr="[timeFormat(datum.value, '%b'), timeFormat(datum.value, '%Y')]",
        labelAngle=0, tickCount=5, grid=True, gridColor="#e7e7e7", labelOverlap=True,
    )  # fmt: skip


CHARTS: dict[str, Callable[[ChartContext], tuple[alt.TopLevelMixin, ChartInfo] | None]] = {
    "employers": employers_chart,
}
"""Every chart by name, in gallery order. Names are what `newsletter.toml` uses."""


# ------------------------------------------------------------------ output


VENDOR_DIR = "vendor"
"""Folder under `docs/charts/` holding the shared chart library."""

_SCRIPT = re.compile(r"<script[^>]*>(.*?)</script>", re.DOTALL)


def vendor_script(charts_root: Path) -> str:
    """Write the chart library once and return its file name.

    The library (Vega, Vega-Lite, and vega-embed) comes bundled inside
    vl-convert, so the site never loads code from an outside server. The
    file name carries vl-convert's version; older copies are removed.

    Args:
        charts_root: The `docs/charts/` folder.

    Returns:
        The file name, such as "vega-1.9.0.post1.js".
    """
    folder = charts_root / VENDOR_DIR
    name = f"vega-{vlc.__version__}.js"  # type: ignore[attr-defined]  # set at runtime; missing from its type stubs
    path = folder / name
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        page = vlc.vegalite_to_html({"mark": "point"}, bundle=True)
        path.write_text(_SCRIPT.findall(page)[0], encoding="utf-8")
        for old in folder.glob("vega-*.js"):
            if old != path:
                old.unlink()
    return name


def linked_rows(spec: dict) -> list[dict]:
    """Every data row with a link in a chart's spec, depth first, in chart order.

    Args:
        spec: The Vega-Lite spec.

    Returns:
        The rows.
    """
    found: list[dict] = []

    def walk(node: object) -> None:
        """Collect linked rows from part of the spec.

        Args:
            node: A dict, list, or value from the spec.
        """
        if isinstance(node, dict):
            values = node.get("values")
            if isinstance(values, list):
                found.extend(row for row in values if isinstance(row, dict) and row.get("href"))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(spec)
    return found


def drill_links(spec: dict) -> list[tuple[str, str]]:
    """Every drill-down link in a chart, with words describing its bar or point.

    These are listed under the chart as ordinary links, because chart
    marks cannot be reached with a keyboard.

    Args:
        spec: The Vega-Lite spec.

    Returns:
        (text, url) pairs in chart order, without repeats or empty count bars.
    """
    found = []
    for row in linked_rows(spec):
        # A zero in a count panel is an empty bar; an employer row with no stated figure still counts.
        if row.get("panel") is not None and row.get("value") == 0:
            continue
        name = row.get("company", row.get("label", ""))
        text = row.get("description") or f"{name}: {row.get('when', '')}"
        found.append((text.rstrip(": "), row["href"]))
    return list(dict.fromkeys(found))


def label_links(spec: dict) -> dict[str, str]:
    """Links for axis labels that name exactly one linked row, so the page can link them.

    A label that stands for several links (an industry in a chart with one
    panel per kind of change) is left out, since no one link is right.

    Args:
        spec: The Vega-Lite spec.

    Returns:
        Label to link.
    """
    links: dict[str, set[str]] = {}
    for row in linked_rows(spec):
        if row.get("label"):
            links.setdefault(str(row["label"]), set()).add(row["href"])
    return {label: next(iter(hrefs)) for label, hrefs in links.items() if len(hrefs) == 1}


def chart_page(spec: dict, info: ChartInfo, library: str, table_url: str, as_of: str) -> str:
    """An interactive chart page that works offline and with assistive technology.

    Links in the chart open in the whole window, not inside the frame that
    embeds the page. Without JavaScript the page shows the PNG and its numbers.
    A menu saves the chart as PNG or SVG; the drawing adds a line naming
    the report the data comes from and the day it was viewed, so a saved
    copy says when it was made, and the file name carries that day too.

    Args:
        spec: The Vega-Lite spec.
        info: The chart's words.
        library: Path from this page to the shared library.
        table_url: Link to the employer table, or "" for no hint below the chart.
        as_of: The date of the report the data comes from, ISO.

    Returns:
        A complete HTML document.
    """
    e = html.escape
    numbers = "".join(f"<li>{e(line)}</li>" for line in info.lines)
    links = "".join(f'<li><a href="{e(url)}" target="_top">{e(text)}</a></li>' for text, url in drill_links(spec))
    link_list = (
        f"<details><summary>Show the businesses behind each bar or point</summary><ul>{links}</ul></details>"
        if links
        else ""
    )
    spec_json = json.dumps(spec, ensure_ascii=False).replace("</", "<\\/")
    labels_json = json.dumps(label_links(spec), ensure_ascii=False).replace("</", "<\\/")
    town_json = json.dumps(TOWN_IN_LABEL.pattern)
    embed = _fluid_embed(spec_json, info) if info.fluid else f"draw(stamp({spec_json}));"
    hint = (
        f'<p class="hint">Select a bar or point to see those businesses.\n'
        f'<a href="{e(table_url)}" target="_top">Open the full table</a>.</p>'
        if table_url
        else ""
    )
    image = f'<img src="{e(info.name)}.png" alt="{e(info.alt)}">'
    source = json.dumps(f"Data from the report of {short_months(long_date(as_of))}")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(info.title)}</title>
<style>
body {{ margin: 0 {FLUID_MARGIN if info.fluid else 0}px; background: #ffffff; color: #191919; font: 16px/1.5 {FONT}; }}
.hint {{ margin: 4px 12px 8px; color: #555555; font-size: 14px; }}
details {{ margin: 0 12px 12px; font-size: 14px; }}
summary {{ cursor: pointer; color: #1b64be; min-height: 24px; }}
details li {{ margin: 4px 0; }}
:focus-visible {{ outline: 3px solid #1b64be; outline-offset: 2px; }}
.sr-only {{ position: absolute; width: 1px; height: 1px; overflow: hidden;
  clip: rect(0 0 0 0); white-space: nowrap; }}
a {{ color: #1b64be; }}
svg a:focus-visible path, svg a:focus-visible rect {{ stroke: #191919; stroke-width: 3px; }}
img {{ max-width: 100%; height: auto; }}
.role-axis-label text {{ pointer-events: auto; cursor: pointer; }}
#chart, #chart.vega-embed {{ display: block; overflow-x: auto; }}
</style>
</head>
<body>
<div id="chart" role="figure" aria-label="{e(info.title)}"></div>
{hint}
{link_list}
<div class="sr-only"><p>{e(info.title)}. In numbers:</p><ul>{numbers}</ul></div>
<noscript>{image}</noscript>
<script src="{e(library)}"></script>
<script>
// Axis labels that name a business open its page too, like its bar or point.
const LABEL_LINKS = {labels_json};
// A drag that starts on a linked mark moves the chart; it should not also open the link.
let pressed = null;
const box = document.getElementById("chart");
box.addEventListener("pointerdown", e => {{ pressed = [e.clientX, e.clientY]; }}, true);
box.addEventListener("click", e => {{
  const from = pressed;
  pressed = null;
  // e.detail is 0 for a keyboard activation, which has no pointer position.
  if (e.detail !== 0 && from && Math.hypot(e.clientX - from[0], e.clientY - from[1]) > 5) {{
    e.stopPropagation(); e.preventDefault(); return;
  }}
  const label = e.target.closest(".role-axis-label text");  // its text includes a town split off below
  const href = label && LABEL_LINKS[label.textContent];
  if (href) window.top.location.href = href;
}}, true);
// Names are drawn bold; set each town in parentheses back to normal weight, as plain_towns does for the image.
// Vega redraws labels when the chart moves, so this runs after every change.
const TOWN_IN_LABEL = new RegExp({town_json});
function plainTowns() {{
  for (const label of box.querySelectorAll('.role-axis-label text[font-weight="bold"]')) {{
    const found = label.querySelector("tspan") ? null : TOWN_IN_LABEL.exec(label.textContent);
    if (!found) continue;
    const town = document.createElementNS("http://www.w3.org/2000/svg", "tspan");
    town.setAttribute("font-weight", "normal");
    town.textContent = " " + found[2];
    label.textContent = found[1];
    label.appendChild(town);
  }}
}}
new MutationObserver(plainTowns).observe(box, {{childList: true, subtree: true, characterData: true}});
// Name the report and the day viewed under the subtitle, so a saved copy says when it was made.
const VIEWED = new Date();
function stamp(spec) {{
  const day = VIEWED.toLocaleDateString("en-US", {{month: "short", day: "numeric", year: "numeric"}});
  const title = typeof spec.title === "object" ? spec.title : {{text: spec.title || ""}};
  title.subtitle = [].concat(title.subtitle || [], {source} + ". Viewed " + day + ".");
  spec.title = title;
  return spec;
}}
// The file name ends with the reader's own date, as YYYY-MM-DD.
const SAVED_AS = {json.dumps(info.name)} + "-" + VIEWED.toLocaleDateString("en-CA");
function draw(spec) {{
  return vegaEmbed("#chart", spec, {{renderer: "svg", loader: {{target: "_top"}}, downloadFileName: SAVED_AS,
      actions: {{export: true, source: false, compiled: false, editor: false}}}})
    .catch(err => {{ document.getElementById("chart").innerHTML = {json.dumps(image)}; console.error(err); }});
}}
{embed}
</script>
</body>
</html>
"""


def _fluid_embed(spec_json: str, info: ChartInfo) -> str:
    """Script that draws a chart as wide as the window, and redraws it when the window is resized.

    Faceted charts cannot use Vega-Lite's own "container" width, so the
    plot's width is set from the window before drawing.

    Args:
        spec_json: The Vega-Lite spec as JSON.
        info: The chart's words, for its name.

    Returns:
        JavaScript.
    """
    room = 2 * FLUID_MARGIN + FLUID_LABEL_ROOM
    return f"""const spec = stamp({spec_json});
let shown = null;
function fit() {{
  const view = spec.spec || spec;
  view.width = Math.max(240, document.documentElement.clientWidth - {room});
  if (shown) shown.finalize();  // release the previous drawing's listeners and timers
  return draw(spec).then(result => {{ shown = result || null; }});
}}
let resizing;
window.addEventListener("resize", () => {{ clearTimeout(resizing); resizing = setTimeout(fit, 200); }});
fit(); // {info.name} fills the window"""


def fixed_today(spec: dict, edition_date: str) -> dict:
    """Copy a spec with "today" pinned to the edition's date.

    The interactive page uses the reader's date (`now()`). The PNG pins it
    to the edition date instead, which is the day the image is made and
    sent, so rebuilding never changes a past edition's images (and never
    adds new copies of them to the repository's history).

    Args:
        spec: A Vega-Lite spec.
        edition_date: ISO date, such as "2026-11-23".

    Returns:
        A new spec.

    Examples:
        >>> fixed_today({"calculate": "now()"}, "2026-11-23")
        {'calculate': 'datetime(2026, 10, 23)'}
    """
    year, month, day = (int(x) for x in edition_date.split("-"))
    pinned = f"datetime({year}, {month - 1}, {day})"  # Vega months count from 0
    return json.loads(json.dumps(spec).replace("now()", pinned))


def save(
    chart: alt.TopLevelMixin,
    info: ChartInfo,
    folder: Path,
    edition_date: str,
    table_url: str = "",
    image: alt.TopLevelMixin | None = None,
) -> ChartInfo:
    """Write a chart as a PNG and an interactive HTML page.

    The spec is not written separately: it is inside the HTML page, and
    kept on `info.spec`.

    Args:
        chart: The chart.
        info: Its words; `files` and `spec` are filled in.
        folder: Output folder (`docs/charts/<edition>/`); created if missing.
        edition_date: The edition's ISO date, for the image's "today".
        table_url: Link to the employer table, for the page's hint.
        image: A different chart for the PNG, such as a calendar limited to
            what the newsletter shows; `chart` when None.

    Returns:
        `info`, with `files` and `spec` set.
    """
    save_page(chart, info, folder, edition_date, table_url)
    return save_image(image or chart, info, folder, edition_date)


def save_page(chart: alt.TopLevelMixin, info: ChartInfo, folder: Path, as_of: str, table_url: str = "") -> ChartInfo:
    """Write a chart's interactive HTML page.

    Args:
        chart: The chart.
        info: Its words; `files["html"]` and `spec` are filled in.
        folder: Output folder, one level under `docs/charts/`; created if missing.
        as_of: The date of the report the data comes from, ISO.
        table_url: Link to the employer table, for the page's hint; "" for none.

    Returns:
        `info`, with its page and spec set.
    """
    folder.mkdir(parents=True, exist_ok=True)
    info.spec = chart.properties(description=info.alt).to_dict()
    library = f"../{VENDOR_DIR}/{vendor_script(folder.parent)}"
    info.files["html"] = folder / f"{info.name}.html"
    write_if_changed(info.files["html"], chart_page(info.spec, info, library, table_url, as_of).encode("utf-8"))
    return info


def save_image(chart: alt.TopLevelMixin, info: ChartInfo, folder: Path, edition_date: str) -> ChartInfo:
    """Write a chart as a PNG, with "today" pinned to the edition's date (`fixed_today`).

    Args:
        chart: The chart to draw.
        info: Its words, for the alt text and the file name; `files["png"]` is filled in.
        folder: Output folder; created if missing.
        edition_date: The edition's ISO date.

    Returns:
        `info`, with its image set.
    """
    folder.mkdir(parents=True, exist_ok=True)
    info.files["png"] = folder / f"{info.name}.png"
    write_if_changed(info.files["png"], draw_png(chart.properties(description=info.alt).to_dict(), edition_date))
    return info


def draw_png(spec: dict, edition_date: str) -> bytes:
    """Draw a Vega-Lite spec as a PNG, with "today" pinned to the edition's date and towns in normal weight.

    Args:
        spec: The spec.
        edition_date: The edition's ISO date.

    Returns:
        The PNG.
    """
    svg = vlc.vegalite_to_svg(fixed_today(spec, edition_date))
    return vlc.svg_to_png(plain_towns(svg), scale=PNG_SCALE)


IMAGE_SPEC = ".image.json"
"""Ending of a chart's saved image spec, drawn later by `draw_saved_images`."""


def save_image_spec(chart: alt.TopLevelMixin, info: ChartInfo, folder: Path) -> ChartInfo:
    """Save the spec of a chart's image, to draw it later without building the chart again.

    Args:
        chart: The chart to draw.
        info: Its words; `files["json"]` is filled in.
        folder: Output folder; created if missing.

    Returns:
        `info`, with its saved spec set.
    """
    folder.mkdir(parents=True, exist_ok=True)
    info.files["json"] = folder / f"{info.name}{IMAGE_SPEC}"
    spec = chart.properties(description=info.alt).to_dict()
    write_if_changed(info.files["json"], (json.dumps(spec, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    return info


def draw_saved_images(folder: Path, edition_date: str) -> int:
    """Draw a PNG beside each image spec in a folder (`save_image_spec`).

    Args:
        folder: The folder.
        edition_date: The newest edition's ISO date, for "today".

    Returns:
        How many images were drawn.
    """
    specs = sorted(folder.glob(f"*{IMAGE_SPEC}"))
    for path in specs:
        png = path.with_name(path.name.removesuffix(IMAGE_SPEC) + ".png")
        write_if_changed(png, draw_png(json.loads(path.read_text(encoding="utf-8")), edition_date))
    return len(specs)


def plain_towns(svg: str) -> str:
    """Set the town in each bold axis label back to normal weight: "**Aquarium** (Syracuse)".

    Vega-Lite draws an axis label in one weight, so the calendar's names
    are drawn bold and the town is split off here, for the image. The
    chart page does the same in the browser (`chart_page`).

    Args:
        svg: A chart drawn as SVG.

    Returns:
        The SVG, with each bold label's town in a normal-weight `tspan`;
        `xml:space` keeps the space before it, which the image renderer
        would otherwise drop.

    Examples:
        >>> plain_towns('<text font-weight="bold">Aquarium (Syracuse)</text>')
        '<text font-weight="bold" xml:space="preserve">Aquarium<tspan font-weight="normal"> (Syracuse)</tspan></text>'
    """

    def split(label: re.Match[str]) -> str:
        """One label, split if it ends with a town.

        Args:
            label: A bold `<text>` element: its attributes and its text.

        Returns:
            The element.
        """
        found = TOWN_IN_LABEL.match(label[2])
        if not found:
            return label[0]
        return f'<text{label[1]} xml:space="preserve">{found[1]}<tspan font-weight="normal"> {found[2]}</tspan></text>'

    return re.sub(r'<text([^>]*font-weight="bold"[^>]*)>([^<]*)</text>', split, svg)


def write_if_changed(path: Path, data: bytes) -> None:
    """Write a file only when its bytes differ, so unchanged files keep their timestamps.

    Args:
        path: The file.
        data: Its new contents.
    """
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)


def write_charts(folder: Path, ctx: ChartContext, extra: list[tuple] | None = None) -> list[ChartInfo]:
    """Write every chart that has data for the charted edition.

    Files of charts that no longer apply (such as "changes" when a
    previous edition is removed) are deleted.

    Args:
        folder: Output folder for this edition's charts.
        ctx: Chart context.
        extra: Charts built elsewhere, such as the newsletter's calendar,
            as (chart, words) or (chart, words, image chart); written
            first and kept like the rest.

    Returns:
        The charts written: `extra`, then `CHARTS` order.
    """
    written = []
    for built in [*(extra or []), *(build(ctx) for build in CHARTS.values())]:
        if built:
            chart, info, *image = built
            written.append(save(chart, info, folder, ctx.edition.edition_date, ctx.table_url(), *image))
    keep = {p for info in written for p in info.files.values()}
    for stale in folder.glob("*.*") if folder.exists() else []:
        if stale not in keep:
            stale.unlink()
    return written


FLUID_MARGIN = 32
"""Pixels kept clear on each side of a chart sized to the window."""

FLUID_LABEL_ROOM = 520
"""Pixels a window-sized calendar leaves for names on the left and date labels on the right."""

IFRAME_EXTRA_HEIGHT = 240
"""Room for the title, subtitle, panel headers, and padding above the rows."""


def site_markdown(charts: list[ChartInfo], edition_id: str) -> str:
    """The charts section of an edition's site page.

    Each chart is embedded interactively, with its title for screen
    readers and its numbers in a collapsed list underneath.

    Args:
        charts: Charts for the edition.
        edition_id: The edition, for file paths.

    Returns:
        Markdown with embedded HTML.
    """
    if not charts:
        return ""
    lines = ["## Charts", ""]
    for c in charts:
        lines += [f"### {c.title}", "", *chart_embed(c, edition_id)]
    return "\n".join(lines)


NUMBERS_SUMMARY_HTML = "<details><summary>Show the numbers in this chart</summary>"
"""Opens the collapsed list of a chart's numbers under it on a site page.

The list is the chart's long text alternative (W3C, complex images). It
is collapsed so the page stays easy to scan; a details element keeps it
available to everyone (DAISY Knowledge Base, details element).
"""


def _list_items(lines: list[str]) -> str:
    """Lines as HTML list items.

    Args:
        lines: Plain text lines.

    Returns:
        The `<li>` elements, escaped.
    """
    return "".join(f"<li>{html.escape(line)}</li>" for line in lines)


def chart_embed(chart: ChartInfo, edition_id: str, groups: dict[str, list[str]] | None = None) -> list[str]:
    """One chart on a site page: interactive, then its numbers in a collapsed list and a link to the image.

    Args:
        chart: The chart.
        edition_id: The folder under `docs/charts/` holding it: an edition,
            or "companies" for business timelines.
        groups: The numbers grouped under headings, such as years, to list
            instead of `chart.lines`.

    Returns:
        Markdown lines with embedded HTML.
    """
    height = max(len(chart.lines), 1) * ROW_HEIGHT + IFRAME_EXTRA_HEIGHT
    prefix = f"../charts/{edition_id}/{chart.name}"
    width = "" if chart.fluid else "max-width:720px"
    items = _list_items(chart.lines)
    if groups is not None:
        items = "".join(
            f"<li><strong>{html.escape(h)}</strong><ul>{_list_items(g)}</ul></li>" for h, g in groups.items()
        )
    return [
        f'<iframe src="{prefix}.html" title="{chart.title}" width="100%" height="{height}" '
        f'style="border:0;{width}" loading="lazy"></iframe>',
        "",
        NUMBERS_SUMMARY_HTML,
        f"<ul>{items}</ul>",
        "</details>",
        "",
        f"[Chart image]({prefix}.png)",
        "",
    ]
