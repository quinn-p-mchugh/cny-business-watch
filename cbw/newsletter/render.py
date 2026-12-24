"""Assemble the newsletter draft for one report."""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from cbw.charts import ChartInfo, chart_embed
from cbw.compare import Comparison
from cbw.knowledge import Track
from cbw.models import Report
from cbw.newsletter import openrouter
from cbw.newsletter.config import LAYOUT, SECTION_NAMES, Audience, Settings, full_report_settings
from cbw.newsletter.digest import (
    Block,
    Updates,
    blocks,
    brief_section,
    candidates,
    dropped_section,
    find_updates,
    line_style,
    more_line,
    rest_section,
    status_lines,
    table_views_line,
)
from cbw.newsletter.sections import events_section, promises_section
from cbw.newsletter.select import model_data
from cbw.newsletter.writer import Writer, fill
from cbw.prose import WARN_NOTE, long_date, report_name
from cbw.site import SiteInfo
from cbw.templates import macro, render


@dataclass(frozen=True)
class NewsletterInput:
    """Everything one newsletter is built from.

    Attributes:
        report: The report.
        previous: The report before it, or None.
        comparison: How they differ.
        tracks: Business history by current entry key.
        site: Site locations, for links.
        report_url: Link to this report's full report page.
        pdf_url: Link to the original PDF.
        charts: Charts written for this report.
        next_report: The report after this one, for the full report's links.
        profiles: Business page slug by entry key, for this report.
        previous_profiles: The same for the previous report, for
            businesses that left the report.
    """

    report: Report
    previous: Report | None
    comparison: Comparison
    tracks: dict[str, Track]
    site: SiteInfo
    report_url: str
    pdf_url: str
    charts: list[ChartInfo] = field(default_factory=list)
    next_report: Report | None = None
    profiles: dict[str, str] = field(default_factory=dict)
    previous_profiles: dict[str, str] = field(default_factory=dict)

    def profile_url(self, key: str, previous: bool = False) -> str:
        """The business page for an entry key, or "" when it has none.

        Args:
            key: An entry key.
            previous: Look the key up in the previous report.

        Returns:
            An absolute address on the site.
        """
        slug = (self.previous_profiles if previous else self.profiles).get(key)
        return f"{self.site.url}/businesses/{slug}.html" if slug else ""


def make_writer(settings: Settings, site: SiteInfo) -> Writer:
    """Set up the model writer, or one that writes nothing.

    Args:
        settings: Newsletter settings.
        site: Site locations, sent to OpenRouter as the app's URL.

    Returns:
        A writer. Its notes say why it writes nothing, if so.
    """
    writer = Writer(settings, None, [])
    if not settings.llm.enabled:
        writer.notes.append("AI paragraphs are turned off in newsletter.toml.")
        return writer
    key = os.environ.get(settings.llm.api_key_env, "")
    if not key:
        writer.notes.append(f"No {settings.llm.api_key_env} secret is set, so no AI paragraphs were written.")
        return writer
    try:
        listed = openrouter.fetch_models()
        models = openrouter.choose_free_models(listed, settings.llm.preferred_models, settings.llm.min_context_tokens)
    except Exception as e:  # any network or format failure means: no paragraphs, not no draft
        writer.notes.append(f"Could not list OpenRouter models ({type(e).__name__}: {e}).")
        return writer
    if not models:
        writer.notes.append("OpenRouter listed no free models.")
    writer.client = openrouter.Client(
        api_key=key,
        site_url=site.url,
        app_name=settings.name,
        max_requests=settings.llm.max_requests,
        timeout=settings.llm.timeout_seconds,
        temperature=settings.llm.temperature,
        reasoning_models=openrouter.reasoning_ids(listed),
    )
    writer.models = models
    writer.notes.append(f"{len(models)} free models available; trying in this order: {', '.join(models[:8])}.")
    return writer


def audience_section(
    inp: NewsletterInput,
    audience: Audience,
    settings: Settings,
    writer: Writer,
    listed: set[str],
    updates: Updates | None = None,
) -> list[str]:
    """One audience's heading, table links, optional paragraph, and lines.

    Args:
        inp: Newsletter input.
        audience: The audience.
        settings: Newsletter settings.
        writer: Model writer, for the optional paragraph (`words` above 0).
        listed: Keys taken by earlier parts; skipped unless
            `repeat_businesses`, and updated in place with every key this
            section takes, even ones its limits leave out.
        updates: Field-level changes since the last report.

    Returns:
        Markdown lines, or none if no entry matches.
    """
    updates = updates if updates is not None else find_updates(inp, settings.changes.redline)
    items = candidates(inp, audience, settings, updates)
    if not settings.repeat_businesses:
        items = [i for i in items if i.entry.key not in listed]
    as_of = inp.report.report_date
    found = blocks(items, audience, settings, as_of, updates)
    if not found:
        return []
    lines = [f"## {audience.title}", ""]
    lines += table_views_line(audience.table_views, inp, settings)
    lines += _paragraph(inp, audience, settings, writer, [i for b in found for i in b.items])
    for block in found:
        lines += _block_lines(block, inp, audience, settings, updates)
    # Every business the section takes, including those its limits cut here, so no later part lists them.
    full = full_report_settings(settings)
    uncapped = next(a for a in full.audiences if a.id == audience.id)
    listed.update(i.entry.key for b in blocks(items, uncapped, full, as_of, updates) for i in b.items)
    return lines


def _paragraph(inp: NewsletterInput, audience: Audience, settings: Settings, writer: Writer, shown: list) -> list[str]:
    """The optional AI paragraph under a section heading, when `words` is above 0.

    Args:
        inp: Newsletter input.
        audience: The section.
        settings: Newsletter settings.
        writer: Model writer.
        shown: The items the section lists, sent to the model.

    Returns:
        Markdown lines: the paragraph, or none.
    """
    if not audience.words:
        return []
    prompt = fill(
        settings.read_prompt(audience.prompt),
        title=audience.title,
        title_lower=audience.title[:1].lower() + audience.title[1:],
        focus=audience.focus,
        report_month=inp.report.report_month,
    )
    paragraph = writer.paragraph(audience.id, prompt, [model_data(i) for i in shown], audience.words)
    return [paragraph, ""] if paragraph else []


def _block_lines(
    block: Block, inp: NewsletterInput, audience: Audience, settings: Settings, updates: Updates
) -> list[str]:
    """One subsection: its heading, lines, and "And N more".

    Args:
        block: The subsection.
        inp: Newsletter input.
        audience: Its section.
        settings: Newsletter settings.
        updates: Field-level changes.

    Returns:
        Markdown lines.
    """
    lines = [f"### {block.title}", ""] if block.title else []
    compare = not inp.comparison.baseline
    lines += status_lines(block.items, audience.fields, line_style(inp, settings, updates), compare)
    more = more_line(block.hidden, inp.report_url)
    return [*lines, *([""] if more and lines and not lines[-1].lstrip().startswith("- ") else []), *more, ""]


CONTENTS_MARK = "\x00on this page\x00"
"""Stands in for "On this page" until every heading below it is known."""


@dataclass(frozen=True)
class _ModelNames:
    """The AI models that wrote paragraphs, read when the template reaches them.

    The layout asks for them near its end, after every part has been
    built, so the list is complete by then.

    Attributes:
        writer: The model writer.
    """

    writer: Writer

    def __bool__(self) -> bool:
        """Whether any model wrote a paragraph.

        Returns:
            True if one did.
        """
        return bool(self.writer.used_models)

    def __str__(self) -> str:
        """The models' names.

        Returns:
            The names, sorted and joined by commas.
        """
        return ", ".join(sorted(self.writer.used_models))


def render_newsletter(inp: NewsletterInput, settings: Settings) -> tuple[str, list[str]]:
    """Build the draft from `templates/newsletter/layout.md`.

    The template places each part with `part("name")`. Jinja fills the
    template in from top to bottom, so each part is built in the order the
    template gives, and a business listed by one part is skipped by the
    parts after it.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings.

    Returns:
        The Markdown draft and notes on what the AI step did.
    """
    writer = make_writer(settings, inp.site)
    if not settings.survey.url:
        writer.notes.append("No survey link: set `[survey] url` in newsletter.toml to add one at the top and end.")
    listed: set[str] = set()
    updates = find_updates(inp, settings.changes.redline)

    def part(name: str, heading: str = "", caller: Callable[[], str] | None = None) -> str:
        """One part, with the template's words for it under its heading.

        Args:
            name: The part's name.
            heading: The template's heading for the part, in place of the
                code's, such as a short one above a chart whose image
                carries its full title.
            caller: The words between `{% call part(...) %}` and `{% endcall %}`, if any.

        Returns:
            The part's Markdown, or "" when it has nothing to show.
        """
        lines = _part(name, inp, settings, writer, listed, updates)
        if lines and heading:
            lines = [f"## {heading}", *lines[1:]]
        note = caller().strip() if caller else ""
        if lines and note:
            lines = [*lines[:2], note, "", *lines[2:]]
        return "\n".join([*lines, ""]) if lines else ""  # ends in a blank line, so the next part starts apart

    text = render(
        LAYOUT,
        full=settings.full,
        name=settings.name,
        month=inp.report.report_month,
        report=report_name(inp.report),
        previous=_report_link(inp.previous),
        next=_report_link(inp.next_report),
        date=long_date(inp.report.report_date),
        tags={s: settings.marks.tag(s) for s in ("new", "updated", "dropped", "listed")},
        warn_note=WARN_NOTE[:1].upper() + WARN_NOTE[1:] + ".",
        survey_url=settings.survey.url,
        site_url=inp.site.url,
        table=f"{inp.site.url}/tables/{inp.report.report_id}.html",
        report_url=inp.report_url,
        pdf_url=inp.pdf_url,
        models=_ModelNames(writer),
        on_this_page=CONTENTS_MARK,
        part=part,
    )
    if writer.client:
        writer.notes.append(f"{writer.client.requests_made} model requests used.")
    return with_contents(text, settings.full), writer.notes


def _report_link(report: Report | None) -> dict[str, str] | None:
    """Another report's date and page, for the links between reports on the website.

    Args:
        report: The report, or None.

    Returns:
        Its date, written out, and its page; or None.
    """
    return {"date": long_date(report.report_date), "page": f"{report.report_id}.html"} if report else None


def kramdown_id(heading: str) -> str:
    """The id the website's Markdown reader gives a heading on its own.

    GitHub Pages reads Markdown with kramdown's GFM parser, which makes an
    id the way GitHub does (`generate_gfm_header_id` in kramdown-parser-gfm):
    lowercase, every character but letters, digits, "_", "-", and spaces
    taken out, then each space made a "-". An emoji at the start leaves a
    leading "-".

    Args:
        heading: A heading's text, without the leading #s.

    Returns:
        The id.

    Examples:
        >>> kramdown_id("➖ Off the list")
        '-off-the-list'
    """
    return re.sub(r"[^\w\- \t]", "", heading.lower()).replace(" ", "-").replace("\t", "-")


def heading_id(heading: str) -> str:
    """The id a heading has on the website's report page, for links to it.

    It is kramdown's id without the "-" an emoji leaves at either end, so a
    link reads "#open-now", not "#-open-now". `with_contents` writes it on
    each heading whose id kramdown would make differently.

    Args:
        heading: A heading's text, without the leading #s.

    Returns:
        The id.

    Examples:
        >>> heading_id("What's happening when: job fairs, hiring")
        'whats-happening-when-job-fairs-hiring'
        >>> heading_id("➖ Off the list")
        'off-the-list'
    """
    return kramdown_id(heading).strip("-")


def _with_ids(text: str) -> str:
    """Give each second- and third-level heading whose id kramdown would start or end with "-" its `heading_id`.

    kramdown reads `{#id}` at the end of a heading as the heading's id.

    Args:
        text: The page's Markdown.

    Returns:
        The Markdown with those headings' ids written out.
    """

    def with_id(match: re.Match[str]) -> str:
        """One heading, with its id written out when kramdown's would differ.

        Args:
            match: A heading line: its #s, then its text.

        Returns:
            The heading line.
        """
        hashes, heading = match.group(1), match.group(2)
        wanted = heading_id(heading)
        return match.group(0) if wanted == kramdown_id(heading) else f"{hashes} {heading} {{#{wanted}}}"

    return re.sub(r"^(#{2,3}) (.+)$", with_id, text, flags=re.MULTILINE)


def with_contents(text: str, full: bool) -> str:
    """Put "On this page", a line of links to the second-level headings below it, where the layout places it.

    The newsletter has no such line, and nor does a page with fewer than
    three headings. Blank lines left by parts with nothing to show are
    taken out, so paragraphs stay one blank line apart. On the report page,
    headings that start with an emoji get ids without a leading "-".

    Args:
        text: The filled-in layout, with `CONTENTS_MARK` where the line goes.
        full: True for the website's report page.

    Returns:
        The page's Markdown.
    """
    before, mark, after = text.partition(CONTENTS_MARK)
    headings = [x[3:] for x in after.split("\n") if x.startswith("## ")]
    if mark and full and len(headings) >= 3:
        # "·", not "|": GitHub Pages reads a line of "|" as a table, which shows as a wide box on phones.
        mark = "**On this page:** " + " · ".join(f"[{h}](#{heading_id(h)})" for h in headings) + "\n"
    else:
        mark = ""
    page = re.sub(r"\n{3,}", "\n\n", before + mark + after)
    return _with_ids(page) if full else page


def render_report(inp: NewsletterInput, settings: Settings) -> str:
    """The full report for the website: the newsletter with every entry and whole paragraphs.

    It is the same renderer with `full_report_settings`, so the report and
    the newsletter can never disagree. The site adds the charts after it.

    Args:
        inp: Newsletter input.
        settings: The newsletter's settings.

    Returns:
        Markdown.
    """
    text, _ = render_newsletter(inp, full_report_settings(settings))
    return text


def chosen_charts(inp: NewsletterInput, settings: Settings) -> list[ChartInfo]:
    """The charts `templates/newsletter/layout.md` places, in its order.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings.

    Returns:
        Charts that exist for this report; names without data are skipped.
    """
    by_name = {c.name: c for c in inp.charts}
    return [by_name[n] for n in dict.fromkeys(settings.order) if n in by_name]


def chart_block(chart: ChartInfo, site: SiteInfo, alt: str = "", title: str = "") -> list[str]:
    """One chart as Markdown: image with alt text and a link to the interactive chart, under an optional title.

    The layout is the `chart` macro in `templates/newsletter/charts.md`.

    Args:
        chart: The chart.
        site: Site locations, for image and page URLs.
        alt: Alt text; the chart's full description when empty.
        title: A bold title line above the image, or "" for none.

    Returns:
        Markdown lines.
    """
    image, page = _chart_addresses(chart, site)
    text = macro("newsletter/charts.md", "chart", title=title, alt=alt or chart.alt, image=image, page=page)
    return text.split("\n")


def _chart_addresses(chart: ChartInfo, site: SiteInfo) -> tuple[str, str]:
    """Where a chart's image and its interactive page are on the web.

    Args:
        chart: The chart.
        site: Site locations.

    Returns:
        The image's address and the page's.
    """
    png = chart.files["png"]
    rel = png.as_posix()[png.as_posix().index("site/charts/") :]
    return site.raw_url(rel), f"{site.url}/{rel.removeprefix('site/').removesuffix('.png')}.html"


def chart_section(inp: NewsletterInput, settings: Settings, name: str) -> list[str]:
    """One chart the layout places, under its own heading.

    The newsletter shows each as an image with short alt text: the items
    are listed in the sections below, so the alt text points there instead
    of repeating them. The full report embeds the interactive chart, with
    its items as text.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings.
        name: The chart's name, such as "calendar".

    Returns:
        Markdown lines, or none when the report has no such chart.
    """
    lines: list[str] = []
    for c in (c for c in inp.charts if c.name == name):
        lines += [f"## {c.title}", ""]
        if settings.full:
            lines += chart_embed(c, inp.report.report_id)
        else:
            alt = macro("newsletter/charts.md", "newsletter_alt", title=c.title, first_sentence=c.alt.split(". ")[0])
            lines += chart_block(c, inp.site, alt)  # the heading names it, so no bold title
        lines += c.notes
    return lines


def chart_gallery(inp: NewsletterInput, settings: Settings) -> str:
    """Every chart not in the draft, ready to paste in, for the draft issue.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings.

    Returns:
        Markdown, or "" if every chart is already in the draft.
    """
    chosen = {c.name for c in chosen_charts(inp, settings)}
    extra = [c for c in inp.charts if c.name not in chosen]
    if not extra:
        return ""
    charts = [
        {"title": c.title, "name": c.name, "audience": c.audience, "alt": c.alt}
        | dict(zip(("image", "page"), _chart_addresses(c, inp.site), strict=True))
        for c in extra
    ]
    return macro("newsletter/charts.md", "gallery", charts=charts).rstrip("\n") + "\n"


def _part(
    name: str, inp: NewsletterInput, settings: Settings, writer: Writer, listed: set[str], updates: Updates
) -> list[str]:
    """Build one part the layout names.

    Args:
        name: A part's name: one of `SECTION_NAMES`, a chart's name, or an audience's id.
        inp: Newsletter input.
        settings: Newsletter settings.
        writer: Model writer.
        listed: Keys already shown; parts add theirs.
        updates: Field-level changes.

    Returns:
        The part's Markdown lines.
    """
    if name not in SECTION_NAMES and name in {c.name for c in inp.charts}:
        return chart_section(inp, settings, name)
    if name not in SECTION_NAMES:
        chosen = [a for a in settings.audiences if a.id == name]  # none when the audience is turned off
        return [text for a in chosen for text in audience_section(inp, a, settings, writer, listed, updates)]
    parts = {
        "brief": lambda: brief_section(inp, settings, updates),
        "rest": lambda: rest_section(inp, settings, updates, listed),
        "dropped": lambda: dropped_section(inp, settings),
        "promises": lambda: promises_section(inp, settings),
        "events": lambda: events_section(inp, settings),
    }
    return parts[name]()


def write_newsletter(path: Path, text: str) -> None:
    """Save a draft.

    Args:
        path: Output file; parent folders are created.
        text: The draft.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
