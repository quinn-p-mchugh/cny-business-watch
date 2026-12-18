"""Write the GitHub Pages site (`docs/`) and its RSS feed."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from cbw.models import Edition
from cbw.prose import long_date, report_name

SITE_TITLE = "CNY Business Watch"
SITE_DESCRIPTION = (
    "See who's hiring, expanding, laying off, or closing in Central New York, "
    "and what changed since the state's last report."
)
DOL_PAGE = "https://dol.ny.gov/statistics-central-ny-expansions-contractions-and-labor-disputes"
JEKYLL_THEME = "jekyll-theme-primer"
FEED_ITEM_LIMIT = 30


@dataclass(frozen=True)
class SiteInfo:
    """Where the site and its files live.

    Attributes:
        repo: GitHub "owner/name".
        subscribe_url: Where readers sign up for the newsletter by email
            (`subscribe_url` in `newsletter.toml`), or "".
    """

    repo: str
    subscribe_url: str = ""

    @property
    def url(self) -> str:
        """The GitHub Pages URL."""
        owner, _, name = self.repo.partition("/")
        return f"https://{owner}.github.io/{name}"

    def raw_url(self, path: str) -> str:
        """Direct link to a file on the main branch, usable as an image source.

        Args:
            path: Repository-relative path.

        Returns:
            The URL.
        """
        return f"https://raw.githubusercontent.com/{self.repo}/main/{path}"

    def pdf_url(self, edition_id: str) -> str:
        """Raw download link for an archived PDF.

        Args:
            edition_id: The edition id.

        Returns:
            The URL.
        """
        return f"https://github.com/{self.repo}/raw/main/archive/{edition_id}.pdf"


def write_config(docs: Path) -> None:
    """Write Jekyll's `_config.yml`.

    `companies/index.md` is the plain-text list of company profiles that
    `llms.txt` links to on GitHub; the site serves the companies table,
    `companies/index.html`, at that address instead, so Jekyll skips it.

    Args:
        docs: The `docs/` folder.
    """
    (docs / "_config.yml").write_text(
        f"title: {SITE_TITLE}\ndescription: >-\n  {SITE_DESCRIPTION}\ntheme: {JEKYLL_THEME}\n"
        "exclude:\n  - companies/index.md\n",
        encoding="utf-8",
    )


def write_edition_pages(
    docs: Path, editions: list[Edition], reports: dict[str, str], extras: dict[str, str] | None = None
) -> None:
    """Write one page per edition from its report.

    Args:
        docs: The `docs/` folder.
        editions: All editions.
        reports: Report Markdown by edition id.
        extras: Markdown to add after the report, by edition id (charts).
    """
    extras = extras or {}
    folder = docs / "editions"
    folder.mkdir(parents=True, exist_ok=True)
    for ed in editions:
        front_matter = f'---\ntitle: "{report_name(ed)}"\n---\n\n'
        (folder / f"{ed.edition_id}.md").write_text(
            front_matter + reports[ed.edition_id] + "\n\n" + extras.get(ed.edition_id, "") + "\n[All reports](../)\n",
            encoding="utf-8",
        )


@dataclass(frozen=True)
class Home:
    """What the home page says about the latest report.

    Attributes:
        new: Businesses new in the latest report (`Comparison.added`).
        updated: Businesses with a changed fact (`Comparison.updated`).
        dropped: Businesses no longer listed (`Comparison.removed`).
        since: Date (ISO) of the report it was compared with; "" for the first report.
        marks: The three statuses as readers see them, such as "🆕 New".
        gap: A note that reports between the two are missing, or "".
        actions: What readers can do here, one per report section:
            (line, section title, the section's anchor on the report page).
    """

    new: int
    updated: int
    dropped: int
    since: str
    marks: tuple[str, str, str]
    gap: str = ""
    actions: tuple[tuple[str, str, str], ...] = ()


HOME_FOR = (
    "For job seekers, people facing a layoff, recruiters, contractors, and anyone keeping an eye on " "local employers."
)
"""Who the site is for, said right under the tagline."""

HOME_VALUE = (
    "**What you get here that the state's website doesn't give you:**",
    "",
    "- **What changed, at a glance.** Each report is compared with the one before: which businesses are new, "
    "which facts changed, and which dropped off.",
    "- **Every report, saved.** The state's website shows only the newest one.",
    "- **Each business's whole history.** Every time the reports mentioned it, and what changed each time.",
    "- **Search and filter.** Find businesses by town, county, industry, stage, jobs, or pay.",
)
"""What this site adds to the state's report, as Markdown lines."""

HOME_SOURCE = (
    "The New York State Department of Labor publishes a short report on employers in Cayuga, Cortland, "
    "Madison, Onondaga, and Oswego counties: who is opening, expanding, closing, or laying people off. "
    "Its website shows only the newest version and doesn't say what changed."
)
"""Where the reports come from, said under "Where this comes from"."""


def _whats_new(home: Home, latest: Edition) -> list[str]:
    """The home page's summary of the latest report, with what each status means.

    Args:
        home: What to say about the latest report.
        latest: The latest edition.

    Returns:
        Markdown lines.
    """
    page = f"editions/{latest.edition_id}.html"
    lines = [f"## What's new in the report of {long_date(latest.edition_date)}", ""]
    if home.since:
        new, updated, dropped = home.marks
        lines += [
            f"Since the report of {long_date(home.since)}, "
            f"**{home.new}** businesses are **{new}**, **{home.updated}** are **{updated}**, "
            f"and **{home.dropped}** are **{dropped}**." + (f" {home.gap}" if home.gap else ""),
            "",
            f"**{new}** means the business wasn't in the previous report. **{updated}** means a fact changed, "
            f"such as a date, a job count, or a project's stage. **{dropped}** means the state stopped listing it, "
            "which usually means it's old news.",
            "",
        ]
    return [*lines, f"**[Read what changed]({page})**", ""]


def _actions(home: Home, latest: Edition) -> list[str]:
    """The home page's list of what readers can do here.

    Args:
        home: What to say about the latest report, with each section's line.
        latest: The latest edition.

    Returns:
        Markdown lines.
    """
    page = f"editions/{latest.edition_id}.html"
    lines = ["## Start with what you need", ""]
    lines += [f"- {line} [{title}]({page}#{anchor})" for line, title, anchor in home.actions]
    lines += [
        "- **Look up a business.** See everything the reports have said about it. [Business profiles](companies/)",
        "- **Search the latest report.** Filter every business by town, industry, stage, jobs, or pay. "
        f"[Search the report of {long_date(latest.edition_date)}](tables/{latest.edition_id}.html)",
        "- **Use the data.** Every business in every report, as a spreadsheet. "
        "[Download the data (CSV)](data/entries.csv)",
        "",
    ]
    return lines


def _follow(site: SiteInfo) -> list[str]:
    """How to hear about each new report.

    Args:
        site: Site locations.

    Returns:
        Markdown lines.
    """
    lines = ["## Get each new report", ""]
    if site.subscribe_url:
        lines.append(f"- **By email:** [subscribe on Substack]({site.subscribe_url}). It's free.")
    lines += ["- **In a feed reader app:** [RSS feed](feed.xml).", ""]
    return lines


def index_markdown(site: SiteInfo, editions: list[Edition], home: Home | None = None) -> str:
    """Build the home page: what this is, what's new, what you can do here, and where it comes from.

    Args:
        site: Site locations.
        editions: All editions, oldest first.
        home: What to say about the latest report; None leaves out "What's new"
            and the report's sections.

    Returns:
        Markdown for `index.md`.
    """
    latest = editions[-1]
    home = home or Home(0, 0, 0, "", ("", "", ""))
    signup = [f"**[Get each new report by email]({site.subscribe_url})**. It's free.", ""] if site.subscribe_url else []
    lines = [f"# {SITE_TITLE}", "", f"**{SITE_DESCRIPTION}**", "", HOME_FOR, "", *HOME_VALUE, "", *signup]
    lines += _whats_new(home, latest) + _actions(home, latest) + _follow(site)
    lines += ["## Every report", ""]
    lines += [
        f"- [{report_name(ed)}](editions/{ed.edition_id}.html) "
        f"([the state's original PDF]({site.pdf_url(ed.edition_id)}))"
        for ed in reversed(editions)
    ]
    lines += [
        "",
        "## Where this comes from",
        "",
        HOME_SOURCE,
        "",
        f"Everything here comes from the [Department of Labor's report]({DOL_PAGE}). Figures are picked out of its "
        "text automatically, so mistakes are possible. Check the original before relying on a single figure.",
        "",
        "This site is independent. It is not affiliated with or endorsed by the Department of Labor.",
        "",
        f"[How it's built: the code on GitHub](https://github.com/{site.repo})",
        "",
    ]
    return "\n".join(lines)


def feed_xml(site: SiteInfo, editions: list[Edition], summaries: dict[str, str], now: datetime) -> str:
    """Build the RSS 2.0 feed, newest edition first.

    Args:
        site: Site locations.
        editions: All editions, oldest first.
        summaries: One-line summary by edition id.
        now: Time for `lastBuildDate`. `write_site` passes the latest
            edition's date, so rebuilding without a new edition changes nothing.

    Returns:
        The feed XML.
    """
    items = []
    for ed in reversed(editions[-FEED_ITEM_LIMIT:]):
        link = f"{site.url}/editions/{ed.edition_id}.html"
        title = html.escape(report_name(ed))
        summary = html.escape(summaries.get(ed.edition_id, ""))
        items.append(
            f"<item><title>{title}</title><link>{link}</link><guid>{link}</guid>"
            f"<description>{summary}</description></item>"
        )
    built = now.strftime("%a, %d %b %Y %H:%M:%S +0000")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
        f"<title>{SITE_TITLE}</title><link>{site.url}/</link>"
        f"<description>{html.escape(SITE_DESCRIPTION)}</description><lastBuildDate>{built}</lastBuildDate>"
        + "".join(items)
        + "</channel></rss>\n"
    )


LAYOUT = """\
<!DOCTYPE html>
<html lang="{{ page.lang | default: site.lang | default: "en-US" }}">
  <head>
    <meta charset="UTF-8">
    <meta http-equiv="X-UA-Compatible" content="IE=edge">
    <meta name="viewport" content="width=device-width, initial-scale=1">

{% seo %}
    <link rel="stylesheet" href="{{ "/assets/css/style.css?v=" | append: site.github.build_revision | relative_url }}">
    {% include head-custom.html %}
  </head>
  <body>
    <div class="container-lg px-3 my-5 markdown-body">
      {% if site.title and site.title != page.title %}
      <h1><a href="{{ "/" | absolute_url }}">{{ site.title }}</a></h1>
      {% endif %}

      {{ content }}

      {% include pitch.html %}
    </div>
  </body>
</html>
"""
"""The Primer theme's page layout, with the site footer from `[pitch] site` added.

Written by the build so the footer appears on every Markdown page. The
theme's GitHub "Improve this page" footer and its heading-link script
(loaded from an outside server) are left out.
"""

LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def markdown_links_to_html(text: str) -> str:
    """Escape text and turn its Markdown links into HTML links.

    Args:
        text: Plain text with "[words](https://...)" links.

    Returns:
        HTML.

    Examples:
        >>> markdown_links_to_html("Hi & [book a time](https://cal.com/x).")
        'Hi &amp; <a href="https://cal.com/x">book a time</a>.'
    """
    escaped = html.escape(text, quote=False)
    return LINK.sub(lambda m: f'<a href="{html.escape(m.group(2))}">{m.group(1)}</a>', escaped)


def footer_html(text: str) -> str:
    """The site footer as HTML, or "" when there is no text.

    Args:
        text: The `[pitch] site` text, with Markdown links.

    Returns:
        A `<footer>` element.
    """
    if not text.strip():
        return ""
    return (
        '<footer class="site-pitch" style="border-top:1px solid #d0d7de;margin-top:3em;padding-top:1em;'
        f'font-size:0.9em;color:#57606a"><p>{markdown_links_to_html(text.strip())}</p></footer>'
    )


def write_layout(docs: Path, pitch: str) -> None:
    """Write the page layout and its footer include.

    Args:
        docs: The `docs/` folder.
        pitch: The `[pitch] site` text.
    """
    (docs / "_layouts").mkdir(parents=True, exist_ok=True)
    (docs / "_includes").mkdir(parents=True, exist_ok=True)
    (docs / "_layouts" / "default.html").write_text(LAYOUT, encoding="utf-8")
    (docs / "_includes" / "pitch.html").write_text(footer_html(pitch) + "\n", encoding="utf-8")


def write_home(docs: Path, site: SiteInfo, editions: list[Edition], home: Home | None = None) -> None:
    """Write the home page, `docs/index.md`.

    Args:
        docs: The `docs/` folder.
        site: Site locations.
        editions: All editions, oldest first.
        home: What to say about the latest report.
    """
    (docs / "index.md").write_text(index_markdown(site, editions, home), encoding="utf-8")


def write_site(
    root: Path,
    site: SiteInfo,
    editions: list[Edition],
    reports: dict[str, str],
    summaries: dict[str, str],
    extras: dict[str, str] | None = None,
) -> None:
    """Write every site file under `root/docs` except the home page (`write_home`).

    Args:
        root: Repository root.
        site: Site locations.
        editions: All editions, oldest first.
        reports: Report Markdown by edition id.
        summaries: One-line summary by edition id.
        extras: Markdown to add to each edition's page, by edition id.
    """
    docs = root / "docs"
    (docs / "data").mkdir(parents=True, exist_ok=True)
    write_config(docs)
    write_edition_pages(docs, editions, reports, extras)
    latest = datetime.fromisoformat(editions[-1].edition_date).replace(tzinfo=UTC)
    (docs / "feed.xml").write_text(feed_xml(site, editions, summaries, latest), encoding="utf-8")
