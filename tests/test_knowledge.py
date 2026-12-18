"""Tests for company tracking, profiles, the graph, and llms.txt."""

import json

from conftest import make_edition, make_entry

from cbw.knowledge import graph, llms_txt, slugify, track_companies, write_knowledge
from cbw.models import Section
from cbw.site import SiteInfo


def three_editions():
    text = "ACME will open a store at 12 Main Street in Cicero (Onondaga County) in March 2027."
    return [
        make_edition("2026-11-23", [make_entry("ACME", text, county="Onondaga", town="Cicero")]),
        make_edition("2026-12-17", [make_entry("ACME INC", text.replace("March", "April"), county="Onondaga")]),
        make_edition("2027-01-20", [make_entry("BETA", "BETA closed.", Section.LAYOFFS)]),
    ]


def test_tracks_follow_renamed_entries():
    tracks = track_companies(three_editions())
    assert [(t.slug, len(t.appearances), t.first_seen, t.last_seen) for t in tracks] == [
        ("acme", 2, "2026-11-23", "2026-12-17"),
        ("beta", 1, "2027-01-20", "2027-01-20"),
    ]


def test_graph_links_companies_places_and_editions():
    g = graph(track_companies(three_editions()))
    ids = {n["id"] for n in g["nodes"]}
    assert {"company:acme", "county:onondaga", "edition:2026-12-17"} <= ids
    listed = [e for e in g["edges"] if e["source"] == "company:acme" and e["type"] == "listed_in"]
    assert len(listed) == 2


def test_write_knowledge(tmp_path):
    (tmp_path / "docs").mkdir()
    editions = three_editions()
    write_knowledge(tmp_path, SiteInfo("owner/repo"), editions)
    profile = (tmp_path / "docs" / "companies" / "acme.md").read_text()
    assert not (tmp_path / "data" / "companies").exists()  # one copy only
    assert "# Acme Inc" in profile
    assert "It is not in the latest report; it was last listed on December 17, 2026." in profile
    assert "~~March~~ **April**" in profile
    assert json.loads((tmp_path / "data" / "graph.json").read_text())["format"] == "node-link"
    assert "raw.githubusercontent.com/owner/repo/main/data/graph.json" in (tmp_path / "docs" / "llms.txt").read_text()


def test_slugify_and_llms_txt():
    assert slugify("LOCKHEED MARTIN’S") == "lockheed-martin-s"
    assert llms_txt(SiteInfo("o/r"), three_editions()).startswith("# CNY Business Watch\n\n> ")


def test_real_edition_profiles(nov2026):
    tracks = track_companies([nov2026])
    assert len(tracks) == len(nov2026.entries)
    assert len({t.slug for t in tracks}) == len(tracks)


def test_profiles_are_published_on_the_site(tmp_path):
    from cbw.knowledge import profile_slugs

    (tmp_path / "docs").mkdir()
    tracks = write_knowledge(tmp_path, SiteInfo("owner/repo"), three_editions())
    page = (tmp_path / "docs" / "companies" / "acme.md").read_text()
    assert page.startswith('---\ntitle: "Acme Inc"\n---')
    assert "### [Report of November 23, 2026](../editions/2026-11-23.html#entry-acme)" in page
    assert "https://github.com/owner/repo/blob/main/docs/companies/acme.md" in page
    index = (tmp_path / "docs" / "companies" / "index.md").read_text()
    assert "- [Acme Inc](acme.html) (last listed December 17, 2026)" in index
    assert profile_slugs(tracks)["2026-12-17"] == {"ACME INC": "acme"}


def test_shared_names_get_their_town():
    from cbw.knowledge import profile_titles

    editions = [
        make_edition(
            "2026-11-23",
            [
                make_entry("STARBUCKS", "A STARBUCKS opens in Camillus.", town="Camillus", company="STARBUCKS"),
                make_entry("STARBUCKS 2", "A STARBUCKS opens in Manlius.", town="Manlius", company="STARBUCKS"),
                make_entry("SAAB", "SAAB opened in DeWitt.", town="DeWitt"),
            ],
        )
    ]
    titles = sorted(profile_titles(track_companies(editions)).values())
    assert titles == ["Saab", "Starbucks, Camillus", "Starbucks, Manlius"]


def test_profile_shows_latest_entry_then_what_changed():
    from cbw.knowledge import company_profile

    editions = three_editions()[:2]
    editions[0].entries[0].expected_when = "March 2027"
    editions[1].entries[0].expected_when = "April 2027"
    (track,) = track_companies(editions)
    page = company_profile(track, "2026-12-17", lambda ed: f"../editions/{ed.edition_id}.html")
    latest = page[page.index("## Latest entry") : page.index("## What changed")]
    assert (
        "*From the state Department of Labor's [report of December 17, 2026]"
        "(../editions/2026-12-17.html#entry-acme-inc), the latest.*"
    ) in latest
    assert "\n> **Acme Inc**" in latest  # DOL's words in a quote block, as in the newsletter
    change = page[page.index("## What changed") : page.index("## Key facts")]
    assert (
        "*Compared with the [report of November 23, 2026](../editions/2026-11-23.html#entry-acme), "
        "where Acme Inc had its previous entry.*"
    ) in change
    assert "- **In short:** Expected date moved from ~~March 2027~~ to **April 2027**." in change
    assert "- **Exact wording** (crossed out: removed; bold: added):\n\n  > " in change
    assert "~~March~~ **April**" in change
    gone = company_profile(track, "2027-01-20")  # no longer listed: its last update still shows
    assert "December 17, 2026. Later reports no longer list it.*" in gone
    assert "## What changed" in gone


def test_companies_table_has_every_business_with_when_it_was_listed():
    from cbw.table import companies_page

    editions = three_editions()
    page = companies_page(track_companies(editions), editions[-1].edition_id)
    assert page.count("<tr data-kind=") == 2
    assert '<th scope="row"><a href="acme.html">Acme Inc</a></th>' in page
    acme = page[page.index('data-company="Acme Inc"') :].split("</tr>")[0]
    assert 'data-status="Off the list"' in acme
    assert 'data-first="2026-11-23" data-last="2026-12-17"' in acme
    assert "<td>November 23, 2026</td><td>December 17, 2026</td>" in acme
    assert 'data-status="Still listed"' in page.split('data-company="Beta"')[1].split("</tr>")[0]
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


def test_site_serves_the_companies_table_not_the_plain_list(tmp_path):
    from cbw.site import write_config
    from cbw.table import write_companies_table

    editions = three_editions()
    path = write_companies_table(tmp_path, track_companies(editions), editions[-1].edition_id, "<footer>f</footer>")
    assert path == tmp_path / "companies" / "index.html"
    assert "<footer>f</footer>\n</main>" in path.read_text()
    write_config(tmp_path)
    assert "exclude:\n  - companies/index.md\n" in (tmp_path / "_config.yml").read_text()


def test_at_a_glance_tells_each_business_story_by_year():
    # Checked against the PDFs of December 19, 2024 and November 23, 2026.
    from conftest import ROOT

    from cbw.knowledge import glance
    from cbw.parse import parse_pdf

    editions = [parse_pdf(ROOT / "archive" / f"{d}.pdf") for d in ("2024-12-19", "2025-01-22", "2026-11-23")]
    tracks = {t.latest.key: t for t in track_companies(editions)}
    latest = editions[-1].edition_id

    def lines(key):
        return glance(tracks[key], latest)

    assert lines("TTM TECHNOLOGIES") == [
        "## At a glance",
        "",
        "- **Now:** Opened.",
        "- **2026:** Opened: $130 million expansion, 400 new jobs, pay of $53,000 to $112,000 a year,"
        " on June 22, 2026.",
        "- **2024:** Planned: $130 million expansion, 400 new jobs, pay of $53,000 to $112,000 a year,"
        " reported December 2024.",
        "",
    ]
    # A layoff's date is not "expected"; the January 2025 report repeats it, so it shows once.
    assert lines("MARQUARDT SWITCHES")[2:4] == [
        "- **Now:** Layoffs.",
        "- **2024:** Layoffs: 180 workers affected, by mid-2025, reported December 2024.",
    ]
    # The next date shows in "Now" while it is still ahead.
    assert lines("MICRON TECHNOLOGY INC")[2] == "- **Now:** Opening soon, expected in 2030."
    assert lines("BARNES & NOBLE")[2].startswith("- **Now:** No longer on the state's list.")


def test_at_a_glance_leaves_out_wording_only_edits():
    from cbw.knowledge import glance

    text = "ACME opened a store in Cicero (Onondaga County) on June 1, 2026."
    editions = [
        make_edition(
            "2026-06-10", [make_entry("ACME", text, stage="opened", event_when="June 1, 2026", event_date="2026-06-01")]
        ),
        make_edition(
            "2026-07-10",
            [
                make_entry(
                    "ACME",
                    text.replace("a store", "its store"),
                    stage="opened",
                    event_when="June 1, 2026",
                    event_date="2026-06-01",
                )
            ],
        ),
    ]
    (track,) = track_companies(editions)
    assert glance(track, "2026-07-10")[2:] == ["- **Now:** Opened.", "- **2026:** Opened on June 1, 2026.", ""]
