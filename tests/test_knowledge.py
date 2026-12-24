"""Tests for business tracking, profiles, the graph, and llms.txt."""

import json
from dataclasses import replace

import pytest
from conftest import ROOT, make_entry, make_report

from cbw.changes import change_text
from cbw.knowledge import (
    business_profile,
    change_summary,
    graph,
    llms_txt,
    slugify,
    track_businesses,
    write_knowledge,
)
from cbw.models import Section
from cbw.site import SiteInfo


@pytest.fixture(scope="module")
def four_reports():
    from cbw.parse import parse_pdf

    return [parse_pdf(ROOT / "archive" / f"{d}.pdf") for d in ("2024-12-19", "2025-01-22", "2026-11-23", "2026-12-14")]


def three_reports():
    text = "ACME will open a store at 12 Main Street in Cicero (Onondaga County) in March 2027."
    return [
        make_report("2026-11-23", [make_entry("ACME", text, county="Onondaga", town="Cicero")]),
        make_report("2026-12-17", [make_entry("ACME INC", text.replace("March", "April"), county="Onondaga")]),
        make_report("2027-01-20", [make_entry("BETA", "BETA closed.", Section.LAYOFFS)]),
    ]


def test_tracks_follow_renamed_entries():
    tracks = track_businesses(three_reports())
    assert [(t.slug, len(t.appearances), t.first_seen, t.last_seen) for t in tracks] == [
        ("acme", 2, "2026-11-23", "2026-12-17"),
        ("beta", 1, "2027-01-20", "2027-01-20"),
    ]


def test_graph_links_businesses_places_and_reports():
    g = graph(track_businesses(three_reports()))
    ids = {n["id"] for n in g["nodes"]}
    assert {"business:acme", "county:onondaga", "report:2026-12-17"} <= ids
    listed = [e for e in g["edges"] if e["source"] == "business:acme" and e["type"] == "listed_in"]
    assert len(listed) == 2


def test_write_knowledge(tmp_path):
    from cbw.charts import draw_saved_images

    (tmp_path / "site").mkdir()
    reports = three_reports()
    write_knowledge(tmp_path, SiteInfo("owner/repo"), reports)
    profile = (tmp_path / "site" / "businesses" / "acme.md").read_text()
    assert not (tmp_path / "data" / "businesses").exists()  # one copy only
    assert "# Acme Inc" in profile
    assert "- **Status:** No longer on the state's list. Last listed in the report of December 17, 2026" in profile
    assert "- **Listed in:** 2 reports, November 23, 2026 to December 17, 2026" in profile
    assert "~~March~~ **April**" in profile
    charts = tmp_path / "site" / "charts" / "businesses"
    # Images are drawn when the site is published, from the saved specs, and never committed.
    assert {p.name for p in charts.iterdir()} == {"acme.html", "acme.image.json", "beta.html", "beta.image.json"}
    assert draw_saved_images(charts, "2027-01-20") == 2
    assert (charts / "acme.png").read_bytes().startswith(b"\x89PNG")
    assert '<iframe src="../charts/businesses/acme.html"' in profile
    (charts / "gone.html").write_text("old")
    write_knowledge(tmp_path, SiteInfo("owner/repo"), reports)
    assert not (charts / "gone.html").exists()  # a business no longer in the data loses its chart
    assert json.loads((tmp_path / "data" / "graph.json").read_text())["format"] == "node-link"
    assert "raw.githubusercontent.com/owner/repo/main/data/graph.json" in (tmp_path / "site" / "llms.txt").read_text()


def test_slugify_and_llms_txt():
    assert slugify("LOCKHEED MARTIN’S") == "lockheed-martin-s"
    assert llms_txt(SiteInfo("o/r"), three_reports()).startswith("# CNY Business Watch\n\n> ")


def test_real_report_profiles(nov2026):
    tracks = track_businesses([nov2026])
    assert len(tracks) == len(nov2026.entries)
    assert len({t.slug for t in tracks}) == len(tracks)


def test_profiles_are_published_on_the_site(tmp_path):
    from cbw.knowledge import profile_slugs

    (tmp_path / "site").mkdir()
    tracks = write_knowledge(tmp_path, SiteInfo("owner/repo"), three_reports())
    page = (tmp_path / "site" / "businesses" / "acme.md").read_text()
    assert page.startswith('---\ntitle: "Acme Inc"\n---')
    assert "### [Report of November 23, 2026](../reports/2026-11-23.html#entry-acme)" in page
    # Links to every profile and the plain text sit under the heading, not at the foot of the page.
    top = page.split("\n\n")[2]
    assert top == (
        "[All business profiles](./) · "
        "[This page as plain text](https://github.com/owner/repo/blob/main/site/businesses/acme.md)"
    )
    assert "Every business in the report" not in page
    index = (tmp_path / "site" / "businesses" / "index.md").read_text()
    assert "- [Acme Inc](acme.html) (last listed December 17, 2026)" in index
    assert profile_slugs(tracks)["2026-12-17"] == {"ACME INC": "acme"}


def test_shared_names_get_their_town():
    from cbw.knowledge import profile_titles

    reports = [
        make_report(
            "2026-11-23",
            [
                make_entry("STARBUCKS", "A STARBUCKS opens in Camillus.", town="Camillus", business="STARBUCKS"),
                make_entry("STARBUCKS 2", "A STARBUCKS opens in Manlius.", town="Manlius", business="STARBUCKS"),
                make_entry("SAAB", "SAAB opened in DeWitt.", town="DeWitt"),
            ],
        )
    ]
    titles = sorted(profile_titles(track_businesses(reports)).values())
    assert titles == ["Saab", "Starbucks, Camillus", "Starbucks, Manlius"]


def test_profile_order_latest_entry_and_history():
    from cbw.knowledge import business_profile

    reports = [*three_reports()[:2], make_report("2027-01-20", [])]
    reports[0].entries[0].expected_when = "March 2027"
    reports[1].entries[0].expected_when = "April 2027"
    reports[2].entries.append(replace(reports[1].entries[0]))  # the same entry, word for word
    (track,) = track_businesses(reports)
    page = business_profile(track, "2027-01-20", lambda ed: f"../reports/{ed.report_id}.html")
    headings = [line for line in page.splitlines() if line.startswith("## ")]
    assert headings == ["## Key facts", "## Latest entry", "## Timeline", "## History"]
    assert "Figures in the latest entry" not in page and "## What changed" not in page
    latest = page[page.index("## Latest entry") : page.index("## Timeline")]
    assert (
        "*From the state Department of Labor's [report of January 20, 2027]"
        "(../reports/2027-01-20.html#entry-acme-inc), the latest.*"
    ) in latest
    assert "change" not in latest.lower() and "~~" not in latest  # what changed is only in the history
    assert '\n> "**Acme Inc**' in latest  # DOL's words in a quote block, as in the newsletter
    history = page[page.index("## History") :]
    # Newest first; the latest report is listed even with no change, so readers see how long nothing changed.
    assert history.index("### [Report of January 20, 2027]") < history.index("### [Report of December 17, 2026]")
    assert history.index("### [Report of December 17, 2026]") < history.index("### [Report of November 23, 2026]")
    # Each report: what changed in a sentence, then the paragraph word by word, with no lead-in.
    assert (
        "### [Report of December 17, 2026](../reports/2026-12-17.html#entry-acme-inc)\n\n"
        "Expected date moved from ~~March 2027~~ to **April 2027**.\n\n> "
    ) in history
    assert "~~March~~ **April**" in history
    assert "Changed since" not in history and "What changed" not in history
    assert "### [Report of January 20, 2027](../reports/2027-01-20.html#entry-acme-inc)\n\nNo change.\n" in history
    assert 'Listed under "Expansions, Openings, Recalls".\n\n> "Acme will open' in history  # the first report in full
    gone = business_profile(track, "2027-02-20")  # no longer listed: its last entry still shows
    assert "January 20, 2027. Later reports no longer list it.*" in gone


def test_profile_shows_the_maintainers_description(monkeypatch):
    import cbw.knowledge
    from cbw.knowledge import business_metadata, business_profile

    (track, _) = track_businesses(three_reports())
    monkeypatch.setattr(
        cbw.knowledge,
        "business_metadata",
        lambda: {"acme": {"description": "A hardware store.", "source": "https://a"}},
    )
    page = business_profile(track, "2027-01-20")
    assert page.index("**Description:** A hardware store. ([source](https://a))") < page.index("## Key facts")
    monkeypatch.setattr(cbw.knowledge, "business_metadata", dict)
    assert "**Description:**" not in business_profile(track, "2027-01-20")
    assert (
        business_metadata.__wrapped__(ROOT / "config" / "business_metadata.toml") == {}
    )  # every example commented out


def test_businesses_table_has_every_business_with_when_it_was_listed():
    from cbw.table import businesses_page

    reports = three_reports()
    page = businesses_page(track_businesses(reports), reports[-1].report_id)
    assert page.count("<tr data-kind=") == 2
    assert '<th scope="row"><a href="acme.html">Acme Inc</a></th>' in page
    acme = page[page.index('data-business="Acme Inc"') :].split("</tr>")[0]
    assert 'data-status="Off the list"' in acme
    assert 'data-first="2026-11-23" data-last="2026-12-17"' in acme
    assert "<td>November 23, 2026</td><td>December 17, 2026</td>" in acme
    assert 'data-status="Still listed"' in page.split('data-business="Beta"')[1].split("</tr>")[0]
    for name in ("town", "county", "category", "status"):
        assert f'name="{name}"' in page
    assert 'data-key="first">First listed' in page and 'data-key="last">Last listed' in page
    assert 'data-noun="businesses"' in page
    assert ">Pay</th>" not in page and 'name="pay"' not in page
    assert 'data-key="date"' not in page and 'data-key="jobs"' not in page
    assert "What is happening" not in page
    assert 'data-text="ACME will open a store at 12 Main Street' in acme  # search still finds the entry's words
    assert "form.pay && form.pay.checked" in page  # the script copes without the Pay stated filter
    assert "Industry is our best guess from the report's wording" in page
    assert not {"—", "’", "…"} & set(page)


def test_site_serves_the_businesses_table_not_the_plain_list(tmp_path):
    from cbw.site import write_config
    from cbw.table import write_businesses_table

    reports = three_reports()
    path = write_businesses_table(tmp_path, track_businesses(reports), reports[-1].report_id, "<footer>f</footer>")
    assert path == tmp_path / "businesses" / "index.html"
    assert "<footer>f</footer>\n</main>" in path.read_text()
    write_config(tmp_path)
    assert "exclude:\n  - businesses/index.md\n" in (tmp_path / "_config.yml").read_text()


def test_timeline_tells_each_business_story_by_year(four_reports):
    # Checked against the PDFs of December 19, 2024 to December 14, 2026.
    from cbw.knowledge import timeline_groups, timeline_rows

    tracks = {t.latest.key: t for t in track_businesses(four_reports)}

    def groups(key):
        return timeline_groups(tracks[key], timeline_rows(tracks[key]))

    # A report with no date of its own is placed on the report's date and says so.
    assert groups("TTM TECHNOLOGIES") == {
        "2026": ["June 22, 2026: Opened, $130 million expansion, 400 new jobs, pay of $53,000 to $112,000 a year."],
        "2024": [
            "Reported December 19, 2024: Planned, $130 million expansion, 400 new jobs, "
            "pay of $53,000 to $112,000 a year."
        ],
    }
    # The January 2025 report repeats the layoff, so it shows once.
    assert groups("MARQUARDT SWITCHES") == {"2025": ["By mid-2025: Layoffs, 180 workers affected."]}
    assert groups("BARNES & NOBLE") == {"2024": ["August 28, 2024: Opened."]}
    # The opening moved twice: summer 2026, then fall 2026, then December 18, 2026.
    assert groups("AQUARIUM") == {
        "2026": [
            "December 18, 2026: Proposed, $85 million, hundreds of construction jobs. Earlier dates: Summer 2026 "
            "(report of January 22, 2025); fall 2026 (report of November 23, 2026)."
        ]
    }


def test_timeline_chart_draws_the_whole_chain_of_moves(four_reports):
    from cbw.knowledge import timeline_rows
    from cbw.newsletter.timeline import business_chart

    tracks = {t.latest.key: t for t in track_businesses(four_reports)}
    rows = timeline_rows(tracks["AQUARIUM"])
    # The row, then one segment for the move before the last: two outlines and two arrows in all.
    assert [(r["label"], r["end"], r["was_end"], r.get("segment", False)) for r in rows] == [
        ("Proposed", "2026-12-18", "2026-12-20", False),
        ("Proposed", "2026-12-20", "2026-09-22", True),
    ]
    chart, info, image = business_chart(rows, "Aquarium", "2026-12-14")
    assert info.title == "Aquarium: what happened when"
    # One timeline: no section title over the rows, in the chart or its text version.
    assert info.lines == ["Aquarium (Syracuse), Proposed: December 18, 2026, moved, was fall 2026."]
    assert chart.to_dict()["facet"]["row"]["header"] is None
    key = chart.to_dict()["title"]["subtitle"]
    assert "Gray dashed outline and arrow: a date an earlier report gave, and where it moved." in key
    ring = timeline_rows(tracks["TTM TECHNOLOGIES"])
    assert ring[0]["reported"] and ring[0]["start"] == ring[0]["end"] == "2024-12-19"
    key = business_chart(ring, "TTM", "2026-12-14")[0].to_dict()["title"]["subtitle"]
    assert "Rings: no date given; placed on the date of the report that gave the news." in key


def test_timeline_charts_pass_the_vega_lite_schema_check(four_reports):
    """`write_timelines` skips the schema check for speed, so check both charts of a few businesses here."""
    from cbw.knowledge import timeline_charts

    tracks = [t for t in track_businesses(four_reports) if t.latest.key in {"AQUARIUM", "TTM TECHNOLOGIES"}]
    assert len(tracks) == 2
    for _, chart, info, image in timeline_charts(tracks, "2026-12-14"):
        chart.to_dict(validate=True)
        image.to_dict(validate=True)
        assert info.lines


def test_section_names_are_quoted_as_dol_prints_them():
    """A move between sections names both in quotes, in DOL's own heading words."""
    before = make_entry("acme", "Acme will open a store.")
    now = make_entry("acme", "Acme will close its store.", section=Section.LAYOFFS)
    assert change_summary(before, now).startswith('Moved to "Layoffs, Closings". ')
    assert change_text(before, now) == (
        'Moved in the report from ~~"Expansions, Openings, Recalls"~~ to **"Layoffs, Closings"**.'
    )


def test_unchanged_since_is_the_report_where_a_fact_last_changed(four_reports):
    # Checked by hand against the PDFs: DOL printed the American Freight paragraph word for word in all
    # four reports, and first listed Byrne Dairy in Cortlandville on January 22, 2025.
    tracks = {t.latest.key: t for t in track_businesses(four_reports) if t.last_seen == "2026-12-14"}
    assert tracks["AMERICAN FREIGHT FURNITURE AND MATTRESS"].unchanged_since == "2024-12-19"
    assert tracks["BYRNE DAIRY"].unchanged_since == "2025-01-22"
    page = business_profile(tracks["AMERICAN FREIGHT FURNITURE AND MATTRESS"], "2026-12-14")
    assert "- **Unchanged since:** The report of December 19, 2024\n" in page


def test_unchanged_since_skips_wording_edits_and_resets_on_a_fact():
    text = "ACME will open a store in Cicero (Onondaga County) in March 2027."
    entries = [
        make_entry("ACME", text, expected_when="March 2027"),
        make_entry("ACME", text.replace("a store", "a new store"), expected_when="March 2027"),  # wording only
        make_entry("ACME", text.replace("March", "April"), expected_when="April 2027"),  # a fact changed
        make_entry("ACME", text.replace("March", "April"), expected_when="April 2027"),
    ]
    dates = ["2026-09-01", "2026-10-01", "2026-11-01", "2026-12-01"]
    reports = [make_report(d, [e]) for d, e in zip(dates, entries, strict=True)]
    (track,) = track_businesses(reports[:2])
    assert track.unchanged_since == "2026-09-01"
    (track,) = track_businesses(reports)
    assert track.unchanged_since == "2026-11-01"
    assert "Unchanged since" in business_profile(track, "2026-12-01")
    (track,) = track_businesses(reports[:3])  # changed in the latest report: no date
    assert track.unchanged_since == ""
    assert "Unchanged since" not in business_profile(track, "2026-11-01")
    (track,) = track_businesses(reports[:1])  # first listed in the latest report
    assert track.unchanged_since == ""


def test_business_pages_link_to_their_own_line_in_each_report():
    """Each line's anchor is its business's id, so two businesses with one name link to their own lines.

    Before, the anchor came from the entry's key, which another Starbucks could hold in an earlier
    report: the Starbucks page linked to a different Starbucks's line in the report of January 22, 2025.
    """
    import re

    for page in sorted((ROOT / "site" / "businesses").glob("*.md")):
        for anchor in re.findall(r"\.html#entry-([a-z0-9-]+)", page.read_text(encoding="utf-8")):
            assert anchor == page.stem, f"{page.name} links to #entry-{anchor}"
