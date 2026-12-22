"""Write the GitHub Pages site (`docs/`) and its RSS feed."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from cbw.checks import MAX_LOW_CONFIDENCE_SHARE, MIN_ENTRIES
from cbw.models import Edition
from cbw.prose import WARN_URL, long_date, report_name

SITE_TITLE = "CNY Business Watch"
SITE_DESCRIPTION = (
    "See which Central New York businesses are hiring, expanding, cutting jobs, or closing, "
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
        footer = "\n[All reports](../#every-report)\n"
        (folder / f"{ed.edition_id}.md").write_text(
            front_matter + reports[ed.edition_id] + "\n\n" + extras.get(ed.edition_id, "") + footer,
            encoding="utf-8",
        )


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


HOME_HEADLINE = "See which Central New York businesses are hiring, expanding, cutting jobs, or closing."
"""The home page's first line, under the site's name."""

HOME_SUBHEAD = "Free and independent. No sign-up needed."
"""The line under the headline."""

DOL_REGION_PAGE = "https://dol.ny.gov/labor-statistics-central-new-york-region"
"""The state's Central New York page, where its latest report and other local job data are posted."""

CLAUDE_URL = "https://www.anthropic.com/claude"
"""Anthropic's page about Claude, the AI model the site was built with."""

SPACY_URL = "https://spacy.io/"
"""spaCy's home page: the grammar tool the parser uses."""

FEEDS_URL = "https://aboutfeeds.com/"
"""A plain explainer of what a feed (RSS) is and how to follow one."""

GITHUB_SIGNUP_URL = "https://docs.github.com/en/get-started/start-your-journey/creating-an-account-on-github"
"""GitHub's guide to creating a free account, needed to report a mistake."""

HOME_HOW_MADE = (
    "## How it's made",
    "",
    "**It all starts with the state's report.** Every business listing comes from the Department of Labor's "
    "report, and every report page here links to the original PDF.",
    "",
    "**The numbers are theirs, not mine.** Job counts, pay, dollar amounts, and dates are taken word for word "
    "from the report. Before a new report goes up, the site checks that each one appears in the state's entry "
    "for that business. It can still put a correct number under the wrong label, so check the original before "
    "you make a big decision.",
    "",
    "**This site was built with the help of AI but does not run on AI.** I made it with "
    f"[Claude, an AI model made by Anthropic]({CLAUDE_URL}). But when a new report comes in, "
    "no AI chatbot reads it, summarizes it, or writes about it. Fixed rules, plus a "
    "grammar tool locked to one version, pull each listing from the report, so the same report always gives the "
    "same result. "
    "I keep it running myself: I fix what breaks, make the upgrades, and review each newsletter before it goes out.",
    "",
    "**Why AI?** This site has a page for every business, a calendar, charts described in text for screen "
    "readers, and more than 170 automatic checks. That's usually a job for a small team. I'm one person doing this "
    "in my spare time. AI let me build it to that standard in about two weeks, and it's why I can keep it free.",
    "",
    "[How it works and how it's checked](about.html)",
    "",
)
"""How the site is made: its source, its checks, and its use of AI, in the maintainer's voice."""

HOME_ORIGIN = (
    "**Why I built this.** When I moved to Syracuse, this report was the best guide I found to which local "
    "businesses were growing, and which to steer clear of. I used it to choose businesses to reach out to before "
    "they posted jobs. Keeping up with it by hand was hard, so I built this, and I made it free so others could "
    "use it too.",
    "",
    "*Quinn McHugh*",
)
"""The maintainer's note on why the site exists, in the first person and signed (AGENTS.md allows first person here)."""

HOME_THANKS = (
    "## Acknowledgements",
    "",
    "This site exists because of the people at the New York State Department of Labor who research and keep this "
    "record. Every business listing here starts with their work.",
    "",
    "**Report prepared by:**  ",
    "New York State Dept. of Labor  ",
    "Division of Policy, Strategy & Research  ",
    "450 South Salina Street, Room 300  ",
    "Syracuse, NY 13202  ",
    "(315) 479-3391",
    "",
    f"[Find the state's latest report and other Central New York job data]({DOL_REGION_PAGE})",
    "",
    "CNY Business Watch is independent. It is not affiliated with or endorsed by the Department of Labor. Please "
    "send questions about this site to me, not to them. "
    "[How to report a mistake on this site](about.html#found-a-mistake)",
    "",
)
"""Thanks to the office that prepares the report, with its address, and the independence note."""


def _intro(home: Home, latest: Edition) -> list[str]:
    """What the state's report is, what's hard about it, and what this site does about it.

    Args:
        home: The counts to show.
        latest: The latest edition.

    Returns:
        Markdown lines.
    """
    page = f"editions/{latest.edition_id}.html"
    counts = (
        f" So far, that's **{home.tracked}** businesses, **{home.listed}** of them in the "
        f"[latest report, from {long_date(latest.edition_date)}]({page})."
        if home.tracked
        else ""
    )
    return [
        "Every few weeks, the New York State Department of Labor puts out a report on businesses in Cayuga, "
        "Cortland, Madison, Onondaga, and Oswego counties that are opening, expanding, laying people off, or "
        "closing. It's one of the best early looks at where local jobs are headed.",
        "",
        "The catch is that it's hard to follow. It's a long PDF that's tough to read on a phone. Each new report "
        "replaces the last one, so the older ones disappear. And nothing marks what changed, so you have to compare "
        "them line by line yourself.",
        "",
        "So I made it easier to keep up with. I save each report here, compare it with the one before, and give "
        f"every business its own page. The job counts, pay, and dates come straight from the state's report.{counts}",
        "",
        f"**[Read the {long_date(latest.edition_date)} report]({page})**",
        "",
    ]


def _find(home: Home, site: SiteInfo, latest: Edition) -> list[str]:
    """Where to go for each thing people come to do, one line each.

    Args:
        home: The report's section anchors.
        site: Site locations.
        latest: The latest edition.

    Returns:
        Markdown lines.
    """
    page = f"editions/{latest.edition_id}.html"
    anchors = dict(home.anchors)

    def section(title: str, text: str) -> str:
        """A link to one section of the latest report, or "" when it has none.

        Args:
            title: The section's heading.
            text: The link's text, which names the section on its own.

        Returns:
            A Markdown link, or "".
        """
        return f"[{text}]({page}#{anchors[title]})" if title in anchors else ""

    jobs = " · ".join(
        x
        for x in (
            section("Hiring now", "Businesses hiring now"),
            section("Jobs announced, hiring later", "Businesses with jobs announced, hiring later"),
        )
        if x
    )
    layoffs = (
        section("Layoffs", "Layoffs in the latest report") or f"[Report of {long_date(latest.edition_date)}]({page})"
    )
    return [
        "## Find what you need",
        "",
        f"- **Looking for work:** {jobs or f'[Report of {long_date(latest.edition_date)}]({page})'}",
        "- **Researching a business:** [A page for every business](companies/)",
        f"- **Tracking layoffs and closings:** {layoffs}",
        f"- **Following the local economy:** [Report of {long_date(latest.edition_date)}]({page})",
        f"- **Using the data:** [Download every business as a spreadsheet (CSV file)](data/entries.csv) · "
        f"[The code on GitHub](https://github.com/{site.repo})",
        "",
    ]


def _follow(site: SiteInfo) -> list[str]:
    """How to hear about each new report.

    Args:
        site: Site locations.

    Returns:
        Markdown lines.
    """
    lines = ["## Get each new report", ""]
    if site.subscribe_url:
        lines.append(f"- **By email:** [Subscribe by email on Substack]({site.subscribe_url}). It's free.")
    lines += [
        f"- **In a feed reader app:** [RSS feed of new reports](feed.xml). [What is a feed?]({FEEDS_URL})",
        "",
    ]
    return lines


def index_markdown(site: SiteInfo, editions: list[Edition], home: Home | None = None) -> str:
    """Build the home page: what this is, where to go, how it's made, who made it, and every report.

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
    lines = [f"# {SITE_TITLE}", "", f"**{HOME_HEADLINE}**", "", HOME_SUBHEAD, ""]
    lines += _intro(home, latest) + _find(home, site, latest) + _follow(site)
    lines += [*HOME_HOW_MADE, *HOME_ORIGIN, "", *HOME_THANKS, "## Every report", ""]
    lines += [
        f"- [{report_name(ed)}](editions/{ed.edition_id}.html) "
        f"([the state's original PDF of {long_date(ed.edition_date)}]({site.pdf_url(ed.edition_id)}))"
        for ed in reversed(editions)
    ]
    return "\n".join([*lines, ""])


def about_markdown(site: SiteInfo) -> str:
    """Build the About page: where the information comes from, how it's processed and checked, and AI's part.

    Args:
        site: Site locations.

    Returns:
        Markdown for `about.md`.
    """
    issues = f"https://github.com/{site.repo}/issues"
    lines = [
        "---",
        'title: "How CNY Business Watch works"',
        "---",
        "",
        "# How CNY Business Watch works",
        "",
        "## Where the information comes from",
        "",
        "Everything here comes from one source: the report on business expansions, contractions, and labor "
        "disputes in Central New York that the New York State Department of Labor's Division of Policy, Strategy & "
        "Research prepares. The state posts it on "
        f"[the Department of Labor's page for the report]({DOL_PAGE}). Each new report replaces the last one there.",
        "",
        "The site checks that page every weekday afternoon and evening. When a new report appears, it saves the PDF "
        "and rebuilds every page. You can find each saved PDF in "
        "[the list of every report on the home page](./#every-report).",
        "",
        "## How a report becomes these pages",
        "",
        "1. The site reads the text of the PDF.",
        "2. It splits the text into one entry per business, in the report's own sections.",
        "3. Fixed rules pick out job counts, pay, dollar amounts, and dates. A grammar tool called "
        f"[spaCy]({SPACY_URL}) helps tell what each number refers to, such as 400 jobs or $400 million, "
        "and which words are town names. It is "
        "locked to one version, so it can't change on its own. It is not a chatbot and writes nothing. The same "
        "report always gives the same result.",
        "4. It compares each business with the report before. A business counts as updated only when a fact "
        "changes: its stage, a date, jobs, workers, pay, money, a "
        f"[WARN notice]({WARN_URL}) (the warning New York requires before large layoffs), or its section. Changes "
        "to wording alone aren't listed.",
        "5. It writes the report page, a page for every business, the charts, and the spreadsheet.",
        "",
        "## How it's checked",
        "",
        "- **Every figure must be in the state's words.** Each job count, pay rate, dollar amount, and date must "
        "appear word for word in that business's entry. If even one doesn't, the whole report is held back from "
        "the site and I get an alert.",
        f"- **A report that looks broken is held back.** That covers one with fewer than {MIN_ENTRIES} entries, one "
        f"where more than {MAX_LOW_CONFIDENCE_SHARE:.0%} of entries have no business name, and one missing its "
        "expansions or layoffs section.",
        "- **Automatic checks run every time the code changes.** There are more than 170. One rebuilds every saved "
        "report from scratch and checks that the result matches what's on the site.",
        "- **I review each newsletter before it goes out.** The website updates on its own, so it relies on the "
        "checks above.",
        "",
        "What the checks can't catch: a correct number under the wrong label. The labels around the state's "
        "figures, such as New, Updated, a project's stage, and totals, are this site's. Check the original before "
        "you make a big decision.",
        "",
        "## How AI was used",
        "",
        "This site was built with the help of AI but does not run on AI. I made it with "
        f"[Claude, an AI model made by Anthropic]({CLAUDE_URL}). But when a new report comes in, "
        "no AI chatbot reads it, summarizes it, or writes about it. I keep it running "
        "myself: I fix what breaks, make the upgrades, and review each newsletter before it goes out.",
        "",
        "## Found a mistake?",
        "",
        f"Please [report a mistake on GitHub]({issues}). You'll need a free GitHub account "
        f"([how to create a GitHub account]({GITHUB_SIGNUP_URL})). Tell me the business, the report's date, and "
        "what looks wrong.",
        "",
        "## The code and the data",
        "",
        f"Anyone can read and reuse [the code on GitHub](https://github.com/{site.repo}) or "
        "[download the data as a spreadsheet (CSV)](data/entries.csv).",
        "",
        "[Back to the CNY Business Watch home page](./)",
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
    (docs / "about.md").write_text(about_markdown(site), encoding="utf-8")
    latest = datetime.fromisoformat(editions[-1].edition_date).replace(tzinfo=UTC)
    (docs / "feed.xml").write_text(feed_xml(site, editions, summaries, latest), encoding="utf-8")
