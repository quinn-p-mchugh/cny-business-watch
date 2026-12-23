"""Write the GitHub Pages site (`docs/`) and its RSS feed."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from cbw.checks import MAX_LOW_CONFIDENCE_SHARE, MIN_ENTRIES
from cbw.models import Edition
from cbw.prose import WARN_URL, long_date, report_name
from cbw.templates import raw, render

if TYPE_CHECKING:  # cbw.charts imports this module, through cbw.knowledge
    from cbw.charts import NewJobs
    from cbw.compare import Comparison

SITE_TITLE = "CNY Business Watch"
SITE_DESCRIPTION = (
    "See which Central New York businesses are hiring, expanding, cutting jobs, or closing, "
    "and what changed since the state's last report."
)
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
        page = render(
            "edition.md", title=report_name(ed), report=reports[ed.edition_id], extras=extras.get(ed.edition_id, "")
        )
        (folder / f"{ed.edition_id}.md").write_text(page, encoding="utf-8")


@dataclass(frozen=True)
class Home:
    """What the home page says about the businesses and the latest report.

    Attributes:
        tracked: Businesses in any report.
        listed: Businesses in the latest report.
        anchors: Report section headings to their anchors on the report page.
    """

    tracked: int = 0
    listed: int = 0
    anchors: tuple[tuple[str, str], ...] = ()


def _sections(home: Home, page: str) -> dict[str, str]:
    """Links to the latest report's sections, by heading.

    Args:
        home: The report's section anchors.
        page: The latest report's page.

    Returns:
        Section heading to link.
    """
    return {title: f"{page}#{anchor}" for title, anchor in home.anchors}


def index_markdown(site: SiteInfo, editions: list[Edition], home: Home | None = None) -> str:
    """Build the home page from `templates/home.md`.

    Args:
        site: Site locations.
        editions: All editions, oldest first.
        home: Counts and the report's section anchors; None leaves out the
            counts and the links to sections.

    Returns:
        Markdown for `index.md`.
    """
    latest = editions[-1]
    home = home or Home()
    page = f"editions/{latest.edition_id}.html"
    return render(
        "home.md",
        site_title=SITE_TITLE,
        repo=site.repo,
        subscribe_url=site.subscribe_url,
        latest_page=page,
        latest_date=long_date(latest.edition_date),
        tracked=home.tracked,
        listed=home.listed,
        sections=_sections(home, page),
    )


@dataclass(frozen=True)
class ReportRow:
    """One report's line on the page of all reports.

    Attributes:
        edition: The edition.
        listed: Businesses in the report, counted as on the home page.
        comparison: The edition compared with the one before it.
        jobs: Jobs figures of the businesses new in it.
    """

    edition: Edition
    listed: int
    comparison: Comparison
    jobs: NewJobs


def reports_markdown(site: SiteInfo, rows: list[ReportRow]) -> str:
    """Build the page of all reports, `docs/editions/index.md`, from `templates/reports.md`.

    Args:
        site: Site locations.
        rows: One per report, in any order; the page lists them newest first.

    Returns:
        Markdown for the page.
    """
    reports = []
    for row in sorted(rows, key=lambda r: r.edition.edition_id, reverse=True):
        ed, c = row.edition, row.comparison
        counts = [] if c.baseline else [len(c.added), len(c.updated), len(c.removed), row.jobs.added, row.jobs.lost]
        reports.append(
            {
                "name": report_name(ed),
                "date": long_date(ed.edition_date),
                "page": f"{ed.edition_id}.html",
                "table": f"../tables/{ed.edition_id}.html",
                "pdf": site.pdf_url(ed.edition_id),
                "listed": f"{row.listed:,}",
                "counts": [f"{n:,}" for n in counts],
                "left_out": "" if c.baseline else row.jobs.note,
            }
        )
    return render("reports.md", reports=reports)


def write_reports_page(docs: Path, site: SiteInfo, rows: list[ReportRow]) -> None:
    """Write the page of all reports, `docs/editions/index.md`.

    Args:
        docs: The `docs/` folder.
        site: Site locations.
        rows: One per report.
    """
    (docs / "editions").mkdir(parents=True, exist_ok=True)
    (docs / "editions" / "index.md").write_text(reports_markdown(site, rows), encoding="utf-8")


def about_markdown(site: SiteInfo) -> str:
    """Build the About page from `templates/about.md`.

    Args:
        site: Site locations.

    Returns:
        Markdown for `about.md`.
    """
    return render(
        "about.md",
        site_title=SITE_TITLE,
        repo=site.repo,
        warn_url=WARN_URL,
        min_entries=MIN_ENTRIES,
        max_unnamed_share=MAX_LOW_CONFIDENCE_SHARE,
    )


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
    items = [
        {
            "title": report_name(ed),
            "link": f"{site.url}/editions/{ed.edition_id}.html",
            "summary": summaries.get(ed.edition_id, ""),
        }
        for ed in reversed(editions[-FEED_ITEM_LIMIT:])
    ]
    return render(
        "feed.xml",
        site_title=SITE_TITLE,
        site_url=site.url,
        site_description=SITE_DESCRIPTION,
        built=now.strftime("%a, %d %b %Y %H:%M:%S +0000"),
        items=items,
    )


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
    return render("footer.html", text=markdown_links_to_html(text.strip())).rstrip("\n")


def write_layout(docs: Path, pitch: str) -> None:
    """Write the page layout and its footer include.

    The layout, `templates/jekyll/default.html`, is the Primer theme's page
    layout with the site footer from `[pitch] site` added, so the footer
    appears on every Markdown page. The theme's GitHub "Improve this page"
    footer and its heading-link script (loaded from an outside server) are
    left out. It is written in Jekyll's own template language, so it is
    copied as it is.

    Args:
        docs: The `docs/` folder.
        pitch: The `[pitch] site` text.
    """
    (docs / "_layouts").mkdir(parents=True, exist_ok=True)
    (docs / "_includes").mkdir(parents=True, exist_ok=True)
    (docs / "_layouts" / "default.html").write_text(raw("jekyll/default.html"), encoding="utf-8")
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
    (docs / "about.md").write_text(about_markdown(site), encoding="utf-8")
    latest = datetime.fromisoformat(editions[-1].edition_date).replace(tzinfo=UTC)
    (docs / "feed.xml").write_text(feed_xml(site, editions, summaries, latest), encoding="utf-8")
