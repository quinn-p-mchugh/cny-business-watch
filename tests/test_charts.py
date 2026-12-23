"""Tests for the accessible charts (cbw/charts.py) and the business table (cbw/table.py)."""

import json

import pytest
import vl_convert as vlc
from conftest import ROOT, make_entry, make_report

from cbw.charts import (
    CHARTS,
    CLOSINGS_COLOR,
    OPENINGS_COLOR,
    ChartContext,
    filter_jobs,
    is_recent,
    new_jobs,
    plural,
    site_markdown,
    write_charts,
)
from cbw.compare import compare_reports
from cbw.models import Fact, Section
from cbw.table import table_page


@pytest.fixture(scope="module")
def nov_charts(nov2026, tmp_path_factory):
    folder = tmp_path_factory.mktemp("charts")
    ctx = ChartContext([nov2026], compare_reports(None, nov2026))
    return {c.name: c for c in write_charts(folder, ctx)}


def test_every_chart_with_data_is_written(nov_charts):
    assert set(nov_charts) == set(CHARTS)
    for chart in nov_charts.values():
        assert chart.files["png"].read_bytes().startswith(b"\x89PNG")
        assert chart.files["html"].stat().st_size and chart.spec
        assert not chart.files["png"].with_suffix(".json").exists()
        assert chart.lines and chart.alt and chart.audience


def test_businesses_leave_out_megaprojects_and_old_news(nov_charts):
    lines = nov_charts["businesses"].lines
    assert lines[0] == "Adding: TTM Technologies, 400."
    assert not any(line.startswith("Adding: MICRON") or "TRAMMELL" in line for line in lines)


def test_every_mark_has_a_screen_reader_label_and_labels_are_not_read_twice(nov_charts):
    svg = vlc.vegalite_to_svg(nov_charts["businesses"].spec)
    assert 'aria-label="TTM Technologies: 400 new jobs"' in svg
    assert "text mark" not in svg


def test_colors_and_text_size(nov_charts):
    spec = nov_charts["businesses"].spec
    assert spec["config"]["axis"]["labelFontSize"] >= 14
    assert spec["config"]["background"] == "#ffffff"
    assert OPENINGS_COLOR in json.dumps(spec) and CLOSINGS_COLOR in json.dumps(spec)


def jobs_entry(key, n, text="It will add jobs in 2026.", section=Section.EXPANSIONS):
    kind = "jobs_new" if section is Section.EXPANSIONS else "jobs_lost"
    return make_entry(key, text, section, facts=[Fact(kind, n, phrase=f"{n} jobs")])


def test_jobs_filter():
    report = make_report("2026-11-23", [
        jobs_entry("BIG", 9000), jobs_entry("OLD", 1500, "It hired 1,500 by 2022."), jobs_entry("OK", 40),
    ])  # fmt: skip
    ctx = ChartContext([report], compare_reports(None, report))
    split = filter_jobs(ctx, report.entries)
    assert [e.key for e in split.counted] == ["OK"]
    assert split.note(5000) == "Projects over 5,000 jobs (Big) left out; 1 older item left out"
    assert is_recent(report.entries[2], 2026, 1) and not is_recent(report.entries[1], 2026, 1)


def test_new_jobs_add_up_only_new_entries_by_the_jobs_charts_rules():
    before = make_report("2026-11-23", [jobs_entry("KEPT", 100)])
    after = make_report("2026-12-14", [
        jobs_entry("KEPT", 100), jobs_entry("NEW", 40), jobs_entry("BIG", 9000),
        jobs_entry("CUT", 12, "It will lay off 12 in 2026.", Section.LAYOFFS),
    ])  # fmt: skip
    jobs = new_jobs(ChartContext([before, after], compare_reports(before, after)))
    assert (jobs.added, jobs.lost) == (40, 12)
    assert jobs.note == "Projects over 5,000 jobs (Big) left out"


def test_stale_chart_files_are_removed(tmp_path):
    (tmp_path / "changes.png").write_bytes(b"old")
    report = make_report("2026-11-01", [jobs_entry("A", 10)])
    write_charts(tmp_path, ChartContext([report], compare_reports(None, report)))
    assert not (tmp_path / "changes.png").exists()


def test_site_markdown(nov_charts):
    md = site_markdown(list(nov_charts.values()), "2026-11-23")
    assert '<iframe src="../charts/2026-11-23/businesses.html"' in md
    assert "<details><summary>Show this chart as a list</summary>" in md
    # One list: the chart's numbers, with each business linked from the report page's folder.
    assert '<li>Adding: <a href="../tables/2026-11-23.html?q=TTM+TECHNOLOGIES">TTM Technologies</a>, 400.</li>' in md
    assert "Chart image" not in md


def test_plural():
    got = [plural(1, "opening"), plural(2, "opening"), plural(0, "closing")]
    assert got == ["1 opening", "2 openings", "0 closings"]


def test_table_page(nov2026):
    page = table_page(nov2026, "../reports/2026-11-23.html")
    assert page.count("<tr data-kind=") == 104
    assert '<label>Industry<select name="category">' in page
    assert '<th scope="col">Pay</th>' in page and 'data-key="date">Date' in page and 'name="pay"' in page
    assert 'role="status" aria-live="polite"' in page
    assert '<th scope="row">TTM Technologies</th>' in page
    assert "<script src" not in page and "<link" not in page  # self-contained
    assert not {"—", "’", "…"} & set(page)  # no em dashes, curly apostrophes, or ellipsis characters


def test_business_marks_link_to_profiles(nov2026, tmp_path):
    from cbw.charts import label_links

    ctx = ChartContext([nov2026], compare_reports(None, nov2026), profiles={"NOVANTA CORPORATION": "novanta"})
    charts = {c.name: c for c in write_charts(tmp_path, ctx)}
    links = label_links(charts["businesses"].spec)
    assert "../../businesses/novanta.html" in links.values()
    # Without a profile, a business links to the table searched for its name.
    assert any("?q=PIEDMONT+AIRLINES" in url for url in links.values())


def test_chart_page_is_self_contained_keyboard_friendly_and_opens_links_in_the_page(nov_charts):
    page = nov_charts["businesses"].files["html"].read_text()
    assert '<script src="../vendor/vega-' in page and "cdn.jsdelivr" not in page
    assert 'loader: {target: "_top"}' in page
    assert "<details>" not in page  # the linked list is under the frame, on the page that embeds it
    assert "<noscript><img" in page


def test_shared_library_is_written_once(nov_charts):
    folder = nov_charts["businesses"].files["html"].parent.parent / "vendor"
    files = list(folder.glob("vega-*.js"))
    assert len(files) == 1 and "vegaEmbed" in files[0].read_text()[-400:]


def test_table_reads_filters_from_the_link(nov2026):
    from cbw.table import table_page

    page = table_page(nov2026, "../reports/2026-11-23.html", profiles={"TTM TECHNOLOGIES": "ttm-technologies"})
    for name in ("town", "theme", "stage", "category", "county", "kind"):
        assert f'name="{name}"' in page
    assert 'name="status"' not in page  # a first report has nothing to compare
    assert "new URLSearchParams(location.search)" in page and "history.replaceState" in page
    assert '<th scope="row"><a href="../businesses/ttm-technologies.html">TTM Technologies</a></th>' in page
    assert 'data-theme="Owner retirement"' in page
    assert 'href="../reports/2026-11-23.html#charts">Back to the charts' in page


def test_table_is_always_light_to_match_the_report(nov2026):
    from cbw.table import table_page

    page = table_page(nov2026, "../reports/2026-11-23.html")
    assert "prefers-color-scheme: dark" not in page and "color-scheme: light" in page


def test_rebuilding_does_not_change_images(nov2026, tmp_path):
    ctx = ChartContext([nov2026], compare_reports(None, nov2026))
    first = {c.name: c.files["png"].read_bytes() for c in write_charts(tmp_path, ctx)}
    second = {c.name: c.files["png"].read_bytes() for c in write_charts(tmp_path, ctx)}
    assert first == second


def test_a_moved_date_was_the_same_milestone(nov2026):
    """A moved date names the old date the newsletter names: Micron's production start, not its earlier milestone."""
    from conftest import ROOT

    from cbw.changes import date_moved, previous_promise
    from cbw.models import Report

    jan2025 = Report.from_dict(json.loads((ROOT / "data" / "reports" / "2025-01-22.json").read_text(encoding="utf-8")))
    old, new = jan2025.by_key()["MICRON TECHNOLOGY INC"], nov2026.by_key()["MICRON TECHNOLOGY INC"]
    assert date_moved(old, new)
    assert previous_promise(old, new) == ("2027-12-31", "in 2027")
    assert not date_moved(None, new) and not date_moved(new, new)


def test_calendar_names_are_bold_and_towns_plain():
    from cbw.charts import plain_towns

    svg = '<text font-weight="bold">Aquarium (Syracuse)</text><text font-weight="bold">Impel</text><text>Oct</text>'
    assert plain_towns(svg) == (
        '<text font-weight="bold" xml:space="preserve">Aquarium<tspan font-weight="normal"> (Syracuse)</tspan></text>'
        '<text font-weight="bold">Impel</text><text>Oct</text>'
    )


def test_an_entry_with_no_year_is_dated_by_the_report_it_has_been_unchanged_since():
    entry = make_entry("A", "A plans a store in Clay.")  # no year in the text
    assert is_recent(entry, 2026, 1)  # new or updated in this report
    assert is_recent(entry, 2026, 1, "2025-01-22")
    assert not is_recent(entry, 2026, 1, "2024-12-19")
    dated = make_entry("B", "B opened in March 2026.")
    assert is_recent(dated, 2026, 1, "2024-12-19")  # a year in the text wins


def test_reprinted_entries_with_jobs_leave_the_jobs_totals():
    # Five entries with jobs figures and no year read the same in every report from December 19, 2024
    # to December 14, 2026, so they count as old news, like entries that mention an old year.
    from cbw.parse import parse_pdf

    reports = [
        parse_pdf(ROOT / "archive" / f"{d}.pdf") for d in ("2024-12-19", "2025-01-22", "2026-11-23", "2026-12-14")
    ]
    ctx = ChartContext(reports, compare_reports(reports[-2], reports[-1]))
    old = {e.key for e in filter_jobs(ctx, reports[-1].entries).old}
    reprinted = {"CLINTON DITCH CO OPERATIVE CO", "DALDROP SBB", "ISPICE", "LOTTE GLOBAL", "PORT OF OSWEGO"}
    assert reprinted <= old
    assert len(old) == 7  # and the 2 that mention a year before 2025


def test_list_under_a_chart_links_whole_names_cut_short_on_the_chart():
    from cbw.charts import ChartInfo, linked_lines

    spec = {"data": {"values": [
        {"label": "Laboratory Alliance of Cent...", "business": "Laboratory Alliance of Central New York, LLC",
         "href": "../../businesses/lab.html"},
        {"label": "Byrne Dairy & Deli (Camillus)", "href": "https://example.org/byrne.html"},
        {"label": "Byrne Dairy", "href": "../../businesses/byrne-dairy.html"},
    ]}}  # fmt: skip
    lines = [
        "Cutting: Laboratory Alliance of Central New York, LLC, 45.",
        "Opening: Byrne Dairy & Deli (Camillus).",
        "Total: 3.",
    ]
    got = linked_lines(ChartInfo("x", "X", "", lines, spec=spec))
    assert got == [
        'Cutting: <a href="../businesses/lab.html">Laboratory Alliance of Central New York, LLC</a>, 45.',
        'Opening: <a href="https://example.org/byrne.html">Byrne Dairy &amp; Deli (Camillus)</a>.',
        "Total: 3.",
    ]
