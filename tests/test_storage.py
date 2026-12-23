"""Tests for archiving, history, fetch parsing, and the site."""

import csv
from datetime import UTC, datetime

import pytest
from conftest import NOV_2026_PDF, make_edition, make_entry

from cbw.archive import archive_pdf, archived_pdfs, next_edition_id
from cbw.fetch import find_pdf_link
from cbw.history import build_history, write_history_csv
from cbw.models import Edition
from cbw.parse import NotTheReportError, ScannedPdfError, parse_pdf
from cbw.site import SiteInfo, feed_xml, index_markdown


def test_archive_pdf_names_by_update_date_and_skips_duplicates(tmp_path):
    data = NOV_2026_PDF.read_bytes()
    assert archive_pdf(data, "test", tmp_path) == "2026-11-23"
    assert archive_pdf(data, "test", tmp_path) is None


def test_archive_pdf_rejects_non_pdfs(tmp_path):
    with pytest.raises(NotTheReportError):
        archive_pdf(b"https://dol.ny.gov/expcont_0.pdf", "link", tmp_path)


def test_next_edition_id(tmp_path):
    (tmp_path / "2026-11-23.pdf").write_bytes(b"x")
    assert next_edition_id("2026-11-23", tmp_path) == "2026-11-23-2"
    assert next_edition_id("2026-12-17", tmp_path) == "2026-12-17"


def test_find_pdf_link_prefers_report_file():
    html = '<a href="/other.pdf">x</a><a href="/files/2026/11/expcont_0.pdf">y</a>'
    assert find_pdf_link(html, "https://dol.ny.gov/page") == "https://dol.ny.gov/files/2026/11/expcont_0.pdf"
    assert find_pdf_link("<p>none</p>", "https://dol.ny.gov/page") is None


def test_history_tracks_first_and_last_seen(tmp_path):
    first = make_edition("2026-11-23", [make_entry("A", "a"), make_entry("B", "b")])
    second = make_edition("2026-12-17", [make_entry("A", "a2")])
    rows = build_history([first, second])
    by_key = {r.key: r for r in rows}
    assert (by_key["A"].first_seen, by_key["A"].last_seen, by_key["A"].editions) == ("2026-11-23", "2026-12-17", 2)
    assert by_key["A"].text == "a2" and by_key["A"].in_latest
    assert not by_key["B"].in_latest
    path = tmp_path / "entries.csv"
    write_history_csv(rows, path)
    assert [r["key"] for r in csv.DictReader(path.open())] == ["A", "B"]


def test_history_keeps_same_name_in_another_town_apart():
    # House rule: the same name in a different town is a different business.
    first = make_edition("2026-11-23", [make_entry("CAFE", "CAFE opened in DeWitt.", town="DeWitt")])
    second = make_edition("2026-12-17", [make_entry("CAFE", "CAFE opened in Fairmount.", town="Fairmount")])
    rows = build_history([first, second])
    assert [(r.key, r.town, r.editions, r.in_latest) for r in rows] == [
        ("CAFE", "DeWitt", 1, False),
        ("CAFE", "Fairmount", 1, True),
    ]


def test_edition_round_trips_through_json(nov2026):
    assert Edition.from_dict(nov2026.to_dict()) == nov2026


def test_site_index_and_feed():
    site = SiteInfo("owner/repo")
    eds = [make_edition("2026-11-23", []), make_edition("2026-12-17", [])]
    index = index_markdown(site, eds)
    assert "[All reports, with what changed in each](editions/)" in index
    assert "## Every report" not in index  # moved to the page of all reports
    assert "By email" not in index  # no signup link without a Substack address
    signup = index_markdown(SiteInfo("owner/repo", subscribe_url="https://x.substack.com"), eds)
    assert "**By email:** [Subscribe by email on Substack](https://x.substack.com)" in signup
    feed = feed_xml(site, eds, {"2026-12-17": "summary & more"}, datetime(2026, 12, 17, tzinfo=UTC))
    assert "https://owner.github.io/repo/editions/2026-12-17.html" in feed
    assert "summary &amp; more" in feed
    assert "<title>Report of December 17, 2026</title>" in feed


def test_all_reports_table_lists_newest_first_with_what_changed():
    from cbw.charts import NewJobs
    from cbw.compare import Comparison
    from cbw.table import ReportRow, reports_page

    first, second = make_edition("2024-11-23", []), make_edition("2026-12-17", [])
    rows = [
        ReportRow(first, 104, Comparison(baseline=True), NewJobs(0, 0, "3 older items left out")),
        ReportRow(
            second,
            1250,
            Comparison(baseline=False, added=["a", "b"], updated=["c"], removed=["d", "e", "f"]),
            NewJobs(1318, 358, "Projects over 5,000 jobs (Micron) left out"),
        ),
    ]
    page = reports_page(SiteInfo("owner/repo"), rows)
    newest = '<a href="2026-12-17.html">Report of December 17, 2026</a>'
    assert page.index(newest) < page.index('<a href="2024-11-23.html">Report of November 23, 2024</a>')
    assert (
        '<tr data-date="2026-12-17" data-year="2026" data-listed="1250" data-new="2" data-updated="1" '
        'data-removed="3" data-added="1318" data-lost="358">' in page
    )
    assert '<td class="num">1,250</td><td class="num">2</td>' in page
    assert '<tr data-date="2024-11-23" data-year="2024" data-listed="104"><th' in page  # first report sorts last
    assert page.count("<td>No earlier report</td>") == 5
    assert '<option value="2026">2026</option><option value="2024">2024</option>' in page
    assert '<input type="date" name="from" min="2024-11-23" max="2026-12-17">' in page
    assert '<button type="button" data-key="added" data-numeric>New jobs announced</button>' in page
    assert "<li>Report of December 17, 2026: Projects over 5,000 jobs (Micron) left out.</li>" in page
    assert "older items" not in page  # the first report's columns aren't counted, so nothing is left out of them
    assert "https://github.com/owner/repo/raw/main/archive/2026-12-17.pdf" in page
    assert 'name="q"' not in page and 'name="kind"' not in page  # no business filters on a table of reports


def test_same_text_with_different_bytes_is_not_a_new_edition(tmp_path):
    data = NOV_2026_PDF.read_bytes()
    assert archive_pdf(data, "first", tmp_path) == "2026-11-23"
    # Same document, different bytes: an extra comment after the end marker.
    assert archive_pdf(data + b"\n% re-encoded\n", "second", tmp_path) is None
    assert sorted(p.name for p in tmp_path.iterdir()) == ["2026-11-23.pdf", "fingerprints.json"]


def test_reissues_sort_after_the_original(tmp_path):
    for name in ("2026-11-23-2", "2026-12-17", "2026-11-23"):
        (tmp_path / f"{name}.pdf").write_bytes(b"x")
    assert [p.stem for p in archived_pdfs(tmp_path)] == ["2026-11-23", "2026-11-23-2", "2026-12-17"]


def blank_pdf() -> bytes:
    """Build a one-page PDF with no text, like a photocopier scan."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >>",
        b"<< /Length 0 >>\nstream\n\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
    out += b"%" + b"x" * 25_000 + b"\n"  # pad past the minimum size check
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def test_scanned_pdf_is_named_as_such(tmp_path):
    path = tmp_path / "scan.pdf"
    path.write_bytes(blank_pdf())
    with pytest.raises(ScannedPdfError, match="not supported"):
        parse_pdf(path)
    with pytest.raises(ScannedPdfError, match="not supported"):
        archive_pdf(path.read_bytes(), "scan", tmp_path / "archive")


def test_home_page_leads_with_what_it_is_then_where_to_go_then_how_its_made():
    from cbw.site import Home

    eds = [make_edition("2026-11-23", [])]
    home = Home(
        tracked=182,
        listed=104,
        anchors=(("Jobs announced, hiring later", "jobs-announced-hiring-later"),),
    )
    index = index_markdown(SiteInfo("owner/repo"), eds, home)
    order = [
        "**See which Central New York businesses are hiring, expanding, cutting jobs, or closing.**",
        "**[Read the November 23, 2026 report](editions/2026-11-23.html)**",
        "## Find what you need",
        "## Get each new report",
        "## How it's made",
        "**Why I built this.**",
        "## Acknowledgements",
    ]
    assert [index.index(x) for x in order] == sorted(index.index(x) for x in order)
    assert (
        "So far, that's **182** businesses, **104** of them in the "
        "[latest report, from November 23, 2026](editions/2026-11-23.html)." in index
    )
    later = "[Businesses with jobs announced, hiring later](editions/2026-11-23.html#jobs-announced-hiring-later)"
    assert later in index
    assert "[How it works and how it's checked](about.html)" in index
    assert "What's new" not in index
    for task in (
        "Looking for work",
        "Researching a business",
        "Tracking layoffs and closings",
        "Following the local economy",
        "Reading past reports",
        "Using the data",
    ):
        assert f"- **{task}:** [" in index


def test_about_page_says_how_reports_are_checked_and_where_to_report_mistakes():
    from cbw.checks import MIN_ENTRIES
    from cbw.site import about_markdown

    about = about_markdown(SiteInfo("owner/repo"))
    assert f"fewer than {MIN_ENTRIES} entries" in about
    assert "more than 10% of entries" in about
    assert "## Found a mistake?" in about
    assert "[report a mistake on GitHub](https://github.com/owner/repo/issues)" in about
