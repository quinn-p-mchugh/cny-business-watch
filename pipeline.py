#!/usr/bin/env python3
"""CNY Business Watch command line.

Usage:
    python pipeline.py fetch   # download DOL's current PDF; archive it if new
    python pipeline.py inbox   # move PDFs dropped in inbox/ into archive/
    python pipeline.py build   # parse every archived report; write data/ and site/
    python pipeline.py newsletter [--report ID]   # write newsletter/<ID>.md (default: latest)

`fetch` and `inbox` set the GitHub Actions step outputs `new` ("true" or
"false") and `reports` (space-separated new report ids).

Any command that finds something a person should look at (a rejected
upload, a PDF that will not parse, a report that fails the sanity checks)
writes it to `problems.md` and sets the step output `problems=true`; the
workflow turns that file into an issue.

`newsletter` writes notes on the AI step (which models answered, what was
rejected) to `newsletter-notes.md` for the workflow to add to the issue.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from dataclasses import dataclass, replace
from pathlib import Path

from cbw.archive import archive_pdf, archived_pdfs
from cbw.charts import VENDOR_DIR, ChartContext, draw_saved_images, new_jobs, site_markdown, write_charts
from cbw.checks import report_problems, review_notes
from cbw.compare import compare_reports
from cbw.fetch import download_current
from cbw.history import build_history, write_history_csv
from cbw.knowledge import BUSINESS_CHARTS, profile_slugs, track_businesses, write_knowledge
from cbw.maintainers import maintainer_notes
from cbw.models import Report
from cbw.newsletter.config import Settings, load_settings
from cbw.newsletter.digest import find_updates
from cbw.newsletter.render import (
    NewsletterInput,
    chart_gallery,
    chosen_charts,
    heading_id,
    render_newsletter,
    render_report,
    write_newsletter,
)
from cbw.newsletter.timeline import calendar
from cbw.parse import NotTheReportError, parse_pdf
from cbw.site import Home, SiteInfo, footer_html, write_home, write_layout, write_site
from cbw.stats import one_line_summary
from cbw.table import ReportRow, write_businesses_table, write_reports_table, write_table

DEFAULT_REPO = "quinn-p-mchugh/cny-business-watch"
"""Used when not running in GitHub Actions, which sets GITHUB_REPOSITORY."""


@dataclass(frozen=True)
class Paths:
    """Repository folders.

    Attributes:
        root: Repository root.
    """

    root: Path

    @property
    def archive(self) -> Path:
        """Archived report PDFs."""
        return self.root / "archive"

    @property
    def inbox(self) -> Path:
        """PDFs uploaded by hand, waiting to be archived."""
        return self.root / "inbox"

    @property
    def data(self) -> Path:
        """Parsed reports and the history CSV."""
        return self.root / "data"

    @property
    def rejected(self) -> Path:
        """Uploads that were not the report, kept for a person to look at."""
        return self.inbox / "rejected"

    @property
    def charts(self) -> Path:
        """Chart images, interactive pages, and specs, one folder per report."""
        return self.root / "site" / "charts"

    @property
    def newsletter(self) -> Path:
        """Newsletter drafts, one per report."""
        return self.root / "newsletter"

    @property
    def newsletter_notes(self) -> Path:
        """Notes from the last newsletter run, for the workflow; never committed."""
        return self.root / "newsletter-notes.md"

    @property
    def problems(self) -> Path:
        """Problems found by the last command, for the workflow to report."""
        return self.root / "problems.md"


def log_problems(paths: Paths, problems: list[str]) -> None:
    """Write problems for the workflow to turn into an issue, and print them.

    Args:
        paths: Repository folders.
        problems: Problems in plain words; nothing is written if empty.
    """
    if not problems:
        return
    for problem in problems:
        print(f"PROBLEM: {problem}", file=sys.stderr)
    with paths.problems.open("a", encoding="utf-8") as f:
        f.writelines(f"- {problem}\n" for problem in problems)
    set_github_output(problems="true")


def set_github_output(**values: str) -> None:
    """Write step outputs when running in GitHub Actions; otherwise do nothing.

    Args:
        **values: Output names and values.
    """
    path = os.environ.get("GITHUB_OUTPUT")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as f:
        for name, value in values.items():
            f.write(f"{name}={value}\n")


def cmd_fetch(paths: Paths) -> list[str]:
    """Download the current report and archive it if new.

    Args:
        paths: Repository folders.

    Returns:
        New report ids (zero or one).
    """
    pdf = download_current()
    report_id = archive_pdf(pdf.body, pdf.url, paths.archive)
    return [report_id] if report_id else []


def inbox_pdfs(inbox: Path) -> list[Path]:
    """List PDFs waiting in the inbox, ignoring hidden files.

    Args:
        inbox: The inbox folder.

    Returns:
        PDF paths, sorted by name.
    """
    return [p for p in sorted(inbox.glob("*")) if not p.name.startswith(".") and p.suffix.lower() == ".pdf"]


def cmd_inbox(paths: Paths) -> list[str]:
    """Archive and remove every PDF in the inbox.

    A file that is not the report moves to `inbox/rejected/` and is
    reported as a problem, so it does not fail every later run.

    Args:
        paths: Repository folders.

    Returns:
        New report ids.
    """
    new: list[str] = []
    problems: list[str] = []
    for pdf in inbox_pdfs(paths.inbox):
        try:
            report_id = archive_pdf(pdf.read_bytes(), f"inbox/{pdf.name}", paths.archive)
        except NotTheReportError as e:
            paths.rejected.mkdir(parents=True, exist_ok=True)
            pdf.rename(paths.rejected / pdf.name)
            problems.append(f"Upload `inbox/{pdf.name}` was rejected and moved to `inbox/rejected/`: {e}")
            continue
        pdf.unlink()
        if report_id:
            new.append(report_id)
    log_problems(paths, problems)
    return new


def parse_archive(paths: Paths) -> tuple[list[Report], list[str]]:
    """Parse every archived PDF and save each as JSON.

    Each PDF is parsed on its own, so one that fails does not stop the
    others. Reports that fail `report_problems` are saved as JSON but
    not returned, so they never reach a report or the newsletter. Entries
    of the reports returned get their `business_id`.

    Args:
        paths: Repository folders.

    Returns:
        Reports that passed, oldest first, and problems found.
    """
    out_dir = paths.data / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    parsed: list[Report] = []
    reports: list[Report] = []
    problems: list[str] = []
    for pdf in archived_pdfs(paths.archive):
        try:
            report = parse_pdf(pdf)
        except Exception as e:  # any parser failure is reported, not fatal
            problems.append(f"`archive/{pdf.name}` could not be parsed: {type(e).__name__}: {e}")
            continue
        parsed.append(report)
        found = report_problems(report)
        if found:
            problems += [f"Report {report.report_id} held back: {p}" for p in found]
            continue
        reports.append(report)
    for track in track_businesses(reports):
        for appearance in track.appearances:
            appearance.entry.business_id = track.slug
    for report in parsed:
        (out_dir / f"{report.report_id}.json").write_text(
            json.dumps(report.to_dict(), indent=1, ensure_ascii=False), encoding="utf-8"
        )
    return reports, problems


def cmd_images(paths: Paths) -> None:
    """Draw each business's timeline image from the spec `build` saved, for publishing the site.

    The publish workflow runs this before building the site, so these
    images are never committed (see `write_timelines`).

    Args:
        paths: Repository folders.
    """
    saved = sorted((paths.data / "reports").glob("*.json"))
    if not saved:
        print("No saved reports yet; run build first.")
        return
    latest = json.loads(saved[-1].read_text(encoding="utf-8"))["report_date"]
    count = draw_saved_images(paths.charts / BUSINESS_CHARTS, latest)
    print(f"Drew {count} business timeline image(s).")


def report_input(
    paths: Paths, site: SiteInfo, settings: Settings, reports: list[Report], index: int, slugs: dict
) -> NewsletterInput:
    """Write a report's charts, including the newsletter's calendar, and return its newsletter input.

    The newsletter and the full report both start here, so they show the
    same charts from the same data.

    Args:
        paths: Repository folders.
        site: Site locations.
        settings: Newsletter settings.
        reports: Publishable reports, oldest first.
        index: Which report.
        slugs: Business page slugs by report id, then entry key.

    Returns:
        The newsletter input, with its charts.
    """
    report_id = reports[index].report_id
    inp = newsletter_input(site, reports, index, [], slugs)
    cal = calendar(inp, settings, find_updates(inp, settings.changes.redline))
    ctx = chart_context(reports[: index + 1], settings, slugs.get(report_id, {}))
    charts = write_charts(paths.charts / report_id, ctx, [cal] if cal else [])
    return replace(inp, charts=charts)


def newsletter_input(site: SiteInfo, reports: list[Report], index: int, charts: list, slugs: dict) -> NewsletterInput:
    """Everything the newsletter and the full report are built from, for one report.

    Both use this, so they always describe a report from the same data.

    Args:
        site: Site locations.
        reports: Publishable reports, oldest first.
        index: Which report.
        charts: Charts written for it.
        slugs: Business page slugs by report id, then entry key (see `profile_slugs`).

    Returns:
        The input.
    """
    report = reports[index]
    previous = reports[index - 1] if index else None
    target = report.report_id
    tracks = {t.latest.key: t for t in track_businesses(reports[: index + 1]) if t.last_seen == target}
    return NewsletterInput(
        report=report,
        previous=previous,
        comparison=compare_reports(previous, report),
        tracks=tracks,
        site=site,
        report_url=f"{site.url}/reports/{target}.html",
        pdf_url=site.pdf_url(target),
        charts=charts,
        next_report=reports[index + 1] if index + 1 < len(reports) else None,
        profiles=slugs.get(target, {}),
        previous_profiles=slugs.get(previous.report_id, {}) if previous else {},
    )


def remove_orphans(paths: Paths) -> None:
    """Delete derived files for reports no longer in the archive.

    Newsletter drafts are kept: they record what was sent. Business
    timeline charts are not per report; `write_knowledge` keeps them.

    Args:
        paths: Repository folders.
    """
    archived = {p.stem for p in archived_pdfs(paths.archive)}
    derived = [
        *(paths.data / "reports").glob("*.json"),
        *(paths.root / "site" / "reports").glob("*.md"),
        *(paths.root / "site" / "tables").glob("*.html"),
        *(paths.root / "site" / "maintainers").glob("*.md"),
    ]
    for folder in paths.charts.glob("*") if paths.charts.exists() else []:
        if folder.is_dir() and folder.name not in archived and folder.name not in (VENDOR_DIR, BUSINESS_CHARTS):
            print(f"Removing {folder.relative_to(paths.root)}: its PDF is no longer archived.")
            shutil.rmtree(folder)
    for path in derived:
        if path.stem not in archived:
            print(f"Removing {path.relative_to(paths.root)}: its PDF is no longer archived.")
            path.unlink()


def chart_context(reports: list[Report], settings: Settings, profiles: dict[str, str] | None = None) -> ChartContext:
    """Set up charts for the last of `reports`.

    Args:
        reports: Reports up to and including the one charted, oldest first.
        settings: Newsletter settings, for the chart filters.
        profiles: Entry key to business profile slug, for drill-down links.

    Returns:
        The chart context.
    """
    previous = reports[-2] if len(reports) > 1 else None
    return ChartContext(
        reports=reports,
        comparison=compare_reports(previous, reports[-1]),
        megaproject_jobs=settings.charts.megaproject_jobs,
        recent_years=settings.charts.recent_years,
        upcoming_days=settings.promises.upcoming_days,
        profiles=profiles or {},
    )


def build_report(
    paths: Paths, site: SiteInfo, settings: Settings, reports: list[Report], index: int, slugs: dict
) -> tuple[str, str, str, ReportRow]:
    """Write one report's table, charts, and maintainers' notes, and render its report page.

    Args:
        paths: Repository folders.
        site: Site locations.
        settings: Newsletter settings.
        reports: Publishable reports, oldest first.
        index: Which report.
        slugs: Business page slugs by report id, then entry key.

    Returns:
        (report Markdown, one-line summary for the feed, Markdown to add
        after the report: the table link, the charts the report doesn't
        show in place, and the maintainers' notes link; its line on the
        table of all reports).
    """
    ed = reports[index]
    inp = report_input(paths, site, settings, reports, index, slugs)
    footer = footer_html(settings.pitch.site)
    since = inp.previous.report_date if inp.previous else ""
    write_table(paths.root / "site", ed, inp.comparison, slugs.get(ed.report_id, {}), footer, since)
    c = inp.comparison
    counts = (None, None, None) if c.baseline else (len(c.added), len(c.removed), len(c.updated))
    maintainers = paths.root / "site" / "maintainers"
    maintainers.mkdir(parents=True, exist_ok=True)
    (maintainers / f"{ed.report_id}.md").write_text(maintainer_notes(ed), encoding="utf-8")
    shown = {
        chart.name for chart in chosen_charts(inp, settings)
    }  # in the report already, where the newsletter has them
    more_charts = [chart for chart in inp.charts if chart.name not in shown]
    notes = f"\n*For maintainers: [parser checks for this report](../maintainers/{ed.report_id}.html).*\n"
    extra = site_markdown(more_charts, ed.report_id) + notes  # the footer already links the table
    row = ReportRow(ed, len(inp.tracks), c, new_jobs(chart_context(reports[: index + 1], settings)))
    return render_report(inp, settings), one_line_summary(ed, *counts), extra, row


def home_info(settings: Settings, site: SiteInfo, reports: list[Report]) -> Home:
    """What the home page says about the businesses and the latest report.

    Counts come from `track_businesses` and the newsletter's input, as
    everywhere else, so the home page and the report never disagree.

    Args:
        settings: Newsletter settings, for section headings.
        site: Site locations.
        reports: Publishable reports, oldest first.

    Returns:
        The home page's summary.
    """
    inp = newsletter_input(site, reports, len(reports) - 1, [], {})
    titles = [a.title for a in settings.audiences] + [g.title for a in settings.audiences for g in a.groups]
    return Home(
        tracked=len(track_businesses(reports)),
        listed=len(inp.tracks),
        anchors=tuple((t, heading_id(t)) for t in titles),
    )


def cmd_build(paths: Paths, site: SiteInfo) -> None:
    """Rebuild all derived files from the archive.

    Args:
        paths: Repository folders.
        site: Site locations.
    """
    remove_orphans(paths)
    reports, problems = parse_archive(paths)
    log_problems(paths, problems)
    if not reports:
        print("No archived reports yet.")
        return
    write_history_csv(build_history(reports), paths.root / "site" / "data" / "entries.csv")
    settings = load_settings(paths.root / "config" / "newsletter.toml")
    site = replace(site, subscribe_url=settings.subscribe_url)
    tracks = write_knowledge(paths.root, site, reports)
    write_businesses_table(paths.root / "site", tracks, reports[-1].report_id, footer_html(settings.pitch.site))
    slugs = profile_slugs(tracks)
    pages, summaries, extras, rows = {}, {}, {}, []
    for i, ed in enumerate(reports):
        pages[ed.report_id], summaries[ed.report_id], extras[ed.report_id], row = build_report(
            paths, site, settings, reports, i, slugs
        )
        rows.append(row)
    write_site(paths.root, site, reports, pages, summaries, extras)
    write_reports_table(paths.root / "site", site, rows, footer_html(settings.pitch.site))
    write_home(paths.root / "site", site, reports, home_info(settings, site, reports))
    write_layout(paths.root / "site", settings.pitch.site)
    print(f"Built {len(reports)} report(s); latest {reports[-1].report_id}.")


def cmd_newsletter(paths: Paths, site: SiteInfo, report_id: str | None) -> Path | None:
    """Write the newsletter draft for one report.

    Args:
        paths: Repository folders.
        site: Site locations.
        report_id: The report, or None for the latest.

    Returns:
        The draft's path, or None if the report is missing or held back.
    """
    reports, problems = parse_archive(paths)
    log_problems(paths, problems)
    ids = [e.report_id for e in reports]
    target = report_id or (ids[-1] if ids else None)
    if target not in ids:
        print(f"No publishable report {target!r}; no newsletter written.")
        return None
    index = ids.index(target)
    settings = load_settings(paths.root / "config" / "newsletter.toml")
    slugs = profile_slugs(track_businesses(reports))
    inp = report_input(paths, site, settings, reports, index, slugs)
    text, notes = render_newsletter(inp, settings)
    notes += review_notes(inp.report, text)
    out = paths.newsletter / f"{target}.md"
    write_newsletter(out, text)
    gallery = chart_gallery(inp, settings)
    if gallery:
        write_newsletter(paths.newsletter / f"{target}-charts.md", gallery)
    paths.newsletter_notes.write_text("".join(f"- {n}\n" for n in notes), encoding="utf-8")
    for note in notes:
        print(f"NOTE: {note}")
    print(f"Wrote {out.relative_to(paths.root)}.")
    return out


def main(argv: list[str] | None = None) -> int:
    """Run one pipeline command.

    Args:
        argv: Command-line arguments without the program name.

    Returns:
        A process exit code.
    """
    parser = argparse.ArgumentParser(description="CNY Business Watch pipeline.")
    parser.add_argument("command", choices=["fetch", "inbox", "build", "newsletter", "images"])
    parser.add_argument("--report", help="Report id for `newsletter` (default: the latest).")
    args = parser.parse_args(argv)
    paths = Paths(Path(__file__).resolve().parent)
    site = SiteInfo(os.environ.get("GITHUB_REPOSITORY", DEFAULT_REPO))
    if args.command == "build":
        cmd_build(paths, site)
        return 0
    if args.command == "newsletter":
        cmd_newsletter(paths, site, args.report)
        return 0
    if args.command == "images":
        cmd_images(paths)
        return 0
    new = cmd_fetch(paths) if args.command == "fetch" else cmd_inbox(paths)
    set_github_output(new="true" if new else "false", reports=" ".join(new))
    return 0


if __name__ == "__main__":
    sys.exit(main())
