"""Tests for the newsletter: settings, model choice, paragraph checks, and the draft."""

from pathlib import Path

import pytest
from conftest import ROOT

from cbw.compare import compare_reports
from cbw.knowledge import track_businesses
from cbw.newsletter import openrouter, render
from cbw.newsletter.config import ConfigError, full_report_settings, load_settings
from cbw.newsletter.openrouter import Client, ModelError, choose_free_models
from cbw.newsletter.render import NewsletterInput, render_newsletter
from cbw.newsletter.writer import numbers_in, problems_with
from cbw.prose import entry_anchor
from cbw.site import SiteInfo

SETTINGS = load_settings(ROOT / "config" / "newsletter.toml")
BANNED = SETTINGS.banned_phrases
OPEN_FOLD = (
    '<details markdown="1" style="margin: 0 0 0.75em 2em">'
    '<summary markdown="span" style="list-style-position: outside">'
)  # a folded line on the website, indented and spaced like a bullet


def test_settings_load_every_audience():
    assert [a.id for a in SETTINGS.audiences] == ["hiring", "later", "openings", "cutting", "building"]
    assert {a.id for a in SETTINGS.audiences} <= set(SETTINGS.order)  # templates/newsletter/layout.md places each
    for audience in SETTINGS.audiences:
        assert (SETTINGS.folder / audience.prompt).exists()


def test_bad_settings_are_rejected(tmp_path):
    text = (ROOT / "config" / "newsletter.toml").read_text().replace('"jobs_new", "role"', '"jobs_new", "nonsense"', 1)
    (tmp_path / "newsletter.toml").write_text(text)
    with pytest.raises(ConfigError, match="nonsense"):
        load_settings(tmp_path / "newsletter.toml")
    text = (
        (ROOT / "config" / "newsletter.toml")
        .read_text()
        .replace('kind = "Closing", sort', 'kind = "Closing", colour', 1)
    )
    (tmp_path / "newsletter.toml").write_text(text)
    with pytest.raises(ConfigError, match="colour"):
        load_settings(tmp_path / "newsletter.toml")


MODELS = [
    {"id": "a/paid", "pricing": {"prompt": "0.000001", "completion": "0.000002"}, "context_length": 128000},
    {"id": "b/small:free", "pricing": {"prompt": "0", "completion": "0"}, "context_length": 4000},
    {"id": "c/big:free", "pricing": {"prompt": "0", "completion": "0"}, "context_length": 128000, "created": 2},
    {"id": "d/zero", "pricing": {"prompt": "0", "completion": "0"}, "context_length": 32000, "created": 1},
    {"id": "e/pref:free", "pricing": {"prompt": "0", "completion": "0"}, "context_length": 32000},
    {"id": "f/image:free", "context_length": 64000, "architecture": {"output_modalities": ["image"]}},
]


def test_choose_free_models():
    assert choose_free_models(MODELS, ("gone/model:free", "e/pref:free"), 16000) == [
        "e/pref:free",
        "c/big:free",
        "d/zero",
    ]


def test_numbers_must_come_from_the_data():
    data = '{"business": "BYRNE DAIRY", "figures": ["224 new jobs", "$1,300"]}'
    assert problems_with("Byrne Dairy plans 224 new jobs.", data, 80, BANNED) == []
    assert problems_with("Byrne Dairy plans 225 new jobs.", data, 80, BANNED) == ["numbers not in the data: 225"]
    assert numbers_in("1,300") == {"1300"}


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("A big plan — really.", "banned phrases"),
        ("**Bold** claims.", "Markdown"),
        ("word " * 200, "words"),
    ],
)
def test_paragraph_rules(text, problem):
    assert any(problem in p for p in problems_with(text, "", 80, BANNED))


class FakeClient(Client):
    """Answers from a script instead of the network."""

    def __init__(self, replies):
        super().__init__(api_key="k", site_url="u", app_name="n", max_requests=50)
        self.replies = list(replies)

    def chat(self, model, system, user):
        self.requests_made += 1
        reply = self.replies.pop(0) if self.replies else "Plain words."
        if isinstance(reply, Exception):
            raise reply
        return reply


def newsletter_input(nov2026):
    site = SiteInfo("owner/repo")
    tracks = {t.latest.key: t for t in track_businesses([nov2026])}
    return NewsletterInput(nov2026, None, compare_reports(None, nov2026), tracks, site, "report", "pdf")


def test_draft_without_a_key_reads_well_on_its_own(nov2026, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    text, notes = render_newsletter(newsletter_input(nov2026), SETTINGS)
    intro = "This newsletter sorts the November 23, 2026 report by kind of news"
    assert intro in text and "New here? See [How this works](report#how-this-works)." in text
    assert "## How this works" in text and "- **🔄 Updated**: A fact changed" in text
    assert "## In 60 seconds\n\n- **Hiring:** **Micron Technology Inc. (Clay)**: 9,000 direct jobs" in text
    opening = "- **Opening:** **Saab (DeWitt)**: Employs 650; $51 million U.S. Navy radar contract."
    assert opening + '\n\n  > "On August 18, 2026, defense' in text  # a first report: the top of each section
    assert "(🆕 New)" not in text  # a first report has nothing to compare
    assert (
        '- **Carvana (Cicero)**: $17 to $35 an hour; 200 full-time jobs.\n\n  > "Online used-car retailer Carvana'
        in text
    )
    body = text.split("\n---\n")[0]
    assert "MICRON TECHNOLOGY" not in body and "updated 2026-11-23" not in body  # no shouting names or ISO dates
    assert not {"—", "’", "…"} & set(text) and " · " not in text.split("---")[0]
    assert "AI model" not in text
    assert any("AI paragraphs are turned off" in n for n in notes)
    assert any("[survey] url" in n for n in notes)


def test_draft_with_ai_on_but_no_key_says_why(nov2026, monkeypatch):
    from dataclasses import replace

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    settings = replace(SETTINGS, llm=replace(SETTINGS.llm, enabled=True))
    _, notes = render_newsletter(newsletter_input(nov2026), settings)
    assert any("No OPENROUTER_API_KEY secret is set" in n for n in notes)


def test_draft_lists_each_business_once(nov2026, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    text, _ = render_newsletter(newsletter_input(nov2026), SETTINGS)
    lists = text[text.index("## Hiring now") : text.index("\n---\n")]
    assert lists.count("**Micron Technology Inc. (Clay)**") == 1  # fits hiring and projects; listed once
    assert lists.count("**TTM Technologies (DeWitt)**") == 1  # fits jobs announced and openings


def test_draft_sections_follow_layout_order(nov2026, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    text, _ = render_newsletter(newsletter_input(nov2026), SETTINGS)
    headings = [
        "## In 60 seconds", "## Coming up", "## Hiring now", "## Jobs announced, hiring later",
        "## Openings and expansions", "## Layoffs and closings", "## Projects and construction", "## Other news",
        "## How this works",
    ]  # fmt: skip
    assert [text.index(h) for h in headings] == sorted(text.index(h) for h in headings)
    assert "Off the list\n" not in text and "Also changed" not in text  # a first report has nothing to compare
    assert "Promised dates that have passed" not in text  # max_overdue = 0


def test_invented_names_are_rejected():
    data = '{"business": "BYRNE DAIRY", "place": "Cortlandville, Cortland"}'
    allowed = SETTINGS.allowed_names
    assert problems_with("The plant in Cortlandville will grow. Byrne Dairy says so.", data, 80, BANNED, allowed) == []
    problems = problems_with("Byrne Dairy joins Acme Foods in Syracuse.", data, 80, BANNED, allowed)
    assert problems == ["names not in the data: Acme, Foods"]


def test_draft_uses_good_paragraphs_and_skips_failing_models(nov2026, monkeypatch):
    from dataclasses import replace

    settings = replace(SETTINGS, audiences=tuple(replace(a, words=70) for a in SETTINGS.audiences))
    replies = [ModelError("x: HTTP 429"), "Openings outnumber closings this month.", "It adds 999 jobs."]
    fake = FakeClient(replies)

    def writer_with_fake(settings, site):
        writer = render.Writer(settings, fake, ["one:free", "two:free", "three:free"])
        return writer

    monkeypatch.setattr(render, "make_writer", writer_with_fake)
    text, notes = render_newsletter(newsletter_input(nov2026), settings)
    assert "Openings outnumber closings this month." in text
    assert "999" not in text
    assert any("HTTP 429" in n for n in notes)
    assert any("numbers not in the data: 999" in n for n in notes)
    assert "drafted by an AI model (three:free, two:free)" in text


def test_client_reads_openai_style_replies(monkeypatch):
    client = Client(api_key="k", site_url="u", app_name="n", max_requests=1)
    monkeypatch.setattr(openrouter, "_post_json", lambda *a: {"choices": [{"message": {"content": " Hi. "}}]})
    assert client.chat("m", "s", "u") == "Hi."
    with pytest.raises(openrouter.BudgetExhaustedError):
        client.chat("m", "s", "u")


def test_client_reports_api_errors(monkeypatch):
    client = Client(api_key="k", site_url="u", app_name="n")
    monkeypatch.setattr(openrouter, "_post_json", lambda *a: {"error": {"message": "Rate limit exceeded"}})
    with pytest.raises(ModelError, match="Rate limit"):
        client.chat("m", "s", "u")


def test_prompt_files_exist():
    for name in ("system.md", "audience.md"):
        assert (Path(ROOT) / "config" / "prompts" / name).read_text().strip()


def test_model_choice_skips_routers_and_non_text_models_and_puts_reasoning_last():
    free = {"prompt": "0", "completion": "0"}
    models = [
        {"id": "openrouter/free", "pricing": free, "context_length": 200000},
        {"id": "google/lyria-3-pro-preview", "pricing": free, "context_length": 64000,
         "architecture": {"input_modalities": ["text"], "output_modalities": ["text", "audio"]}},
        {"id": "x/thinker:free", "pricing": free, "context_length": 64000, "created": 9,
         "supported_parameters": ["reasoning", "max_tokens"]},
        {"id": "y/plain:free", "pricing": free, "context_length": 32000, "created": 1,
         "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]}},
    ]  # fmt: skip
    assert choose_free_models(models, (), 16000) == ["y/plain:free", "x/thinker:free"]
    assert openrouter.reasoning_ids(models) == {"x/thinker:free"}


def test_reasoning_models_get_reasoning_settings(monkeypatch):
    sent = []

    def fake_post(url, body, headers, timeout):
        sent.append(body)
        return {"choices": [{"message": {"content": "Hi."}}]}

    monkeypatch.setattr(openrouter, "_post_json", fake_post)
    client = Client(api_key="k", site_url="u", app_name="n", reasoning_models={"think:free"})
    client.chat("think:free", "s", "u")
    client.chat("plain:free", "s", "u")
    assert sent[0]["reasoning"] == openrouter.REASONING_SETTINGS
    assert "reasoning" not in sent[1]


def test_empty_reply_says_why(monkeypatch):
    reply = {"choices": [{"message": {"content": None}, "finish_reason": "length"}]}
    monkeypatch.setattr(openrouter, "_post_json", lambda *a: reply)
    with pytest.raises(ModelError, match="finish_reason=length .ran out of tokens"):
        Client(api_key="k", site_url="u", app_name="n").chat("m", "s", "u")


def test_calendar_in_draft_and_the_rest_in_the_gallery(nov2026, tmp_path, monkeypatch):
    from dataclasses import replace

    from cbw.charts import ChartContext, write_charts
    from cbw.newsletter.digest import find_updates
    from cbw.newsletter.render import chart_gallery
    from cbw.newsletter.timeline import calendar

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    inp = newsletter_input(nov2026)
    cal = calendar(inp, SETTINGS, find_updates(inp, True))
    assert cal[2] is not None  # the image has its own, windowed chart
    folder = tmp_path / "site" / "charts" / "2026-11-23"
    charts = write_charts(folder, ChartContext([nov2026], compare_reports(None, nov2026)), [cal])
    inp = replace(inp, charts=charts)
    text, _ = render_newsletter(inp, SETTINGS)
    assert "## Timeline\n\n![What's happening when: job fairs, hiring, layoffs, and projects." in text  # short heading
    assert "site/charts/2026-11-23/calendar.png" in text and "businesses.png" not in text
    assert "The same items are listed in the sections below.](" in text  # short alt text
    assert text.index("## In 60 seconds") < text.index("## Timeline") < text.index("## Hiring now")
    gallery = chart_gallery(inp, SETTINGS)
    assert "Name: `businesses`" in gallery and "`calendar`" not in gallery
    assert gallery.count("Alt text: ") == len(charts) - 1


def test_calendar_image_pins_today_to_the_report_date(nov2026):
    """The PNG draws "today" on the report's date, so rebuilding later does not change it."""
    import json

    import vl_convert as vlc

    from cbw.charts import fixed_today
    from cbw.newsletter.digest import find_updates
    from cbw.newsletter.timeline import calendar

    inp = newsletter_input(nov2026)
    _, _, image = calendar(inp, SETTINGS, find_updates(inp, True))
    pinned = json.dumps(fixed_today(image.to_dict(), "2026-11-23"))
    assert "now()" not in pinned and "datetime(2026, 10, 23)" in pinned
    assert vlc.vegalite_to_svg(json.loads(pinned)).startswith("<svg")


def test_calendar_shows_every_promised_date(nov2026):
    """Each other promise is a mark on the business's row; a business at a job fair gets its own row for them."""
    from cbw.newsletter.digest import find_updates
    from cbw.newsletter.timeline import site_rows

    inp = newsletter_input(nov2026)
    rows = site_rows(inp, SETTINGS, find_updates(inp, True))
    micron = [(r["lane"], r["when"]) for r in rows if r["label"] == "Micron Technology Inc. (Clay)"]
    assert micron == [
        ("Job fairs and other events", "October 21, 2026"),
        ("Hiring, openings, and expansions", "Opening soon: In 2030"),
        ("Hiring, openings, and expansions", "Expected: In 2033"),
        ("Hiring, openings, and expansions", "Expected: In 2041"),
        ("Hiring, openings, and expansions", "Expected: June 2027"),
    ]
    extra = next(r for r in rows if r.get("extra") and r["date"] == "In 2041")
    assert extra["description"].endswith('"The last (fourth) fabrication facility would be completed in 2041."')


def test_calendar_holds_every_dated_entry_and_the_image_its_window(nov2026):
    from cbw.newsletter.digest import find_updates
    from cbw.newsletter.timeline import image_rows, later_notes, site_rows, window

    inp = newsletter_input(nov2026)
    rows = site_rows(inp, SETTINGS, find_updates(inp, True))
    first, last = window(inp, SETTINGS)
    assert (first, last) == ("2026-08-25", "2027-11-23")  # calendar_days_back 90, calendar_days_ahead 365
    own = [(r["lane"], r["label"]) for r in rows if not r.get("extra")]
    assert len({r["description"] for r in rows}) == len(rows) and len(set(own)) == len(
        own
    )  # each business once per group
    lanes = {r["lane"] for r in rows}
    assert {"Hiring, openings, and expansions", "Layoffs and closings"} <= lanes  # one group per kind of news
    seven = next(r for r in rows if r["label"] == "7 Brew (Oswego)")  # the town goes with the name
    assert (seven["lane"], seven["when"]) == ("Hiring, openings, and expansions", "Opened: September 14, 2026")
    assert min(r["end"] for r in rows) >= first  # rows ending before the window would show no mark
    assert max(r["end"] for r in rows) > last  # later dates stay, for dragging forward
    shown = image_rows(rows, first, last)
    assert shown and all(first <= r["start"] <= r["end"] <= last for r in shown)
    aquarium = next(r for r in shown if r["label"] == "Aquarium (Syracuse)")
    assert (aquarium["start"], aquarium["end"], aquarium["exact"]) == ("2026-09-22", "2026-12-20", False)
    joes = next(
        r for r in shown if r["label"] == "Trader Joe's (Camillus)"
    )  # "by the end of 2026": a deadline, not a day
    assert (joes["start"], joes["end"], joes["exact"]) == ("2026-11-23", "2026-12-31", False)
    assert [(r["start"], r["end"], r["exact"]) for r in shown if r["label"] == "FedEx (North Syracuse)"] == [
        ("2026-08-25", "2026-08-28", False)  # "between August 3 and August 28", cut to the window
    ]
    later = {**rows[0], "start": "2028-03-20", "end": "2028-06-20", "date": "Spring 2028", "what": "Planned",
             "lane": "Projects", "place": "Clay", "status": ""}  # fmt: skip
    notes = later_notes([*rows, later], last)  # soonest first: Micron's 2030, 2033, and 2041 come after
    assert notes[2].startswith("- **Spring 2028:** ") and notes[2].endswith(" (Clay), planned (projects).")
    assert later_notes(rows, "2099-01-01") == []


def test_hiring_now_comes_before_jobs_announced_and_skips_old_news(nov2026, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    text, _ = render_newsletter(newsletter_input(nov2026), SETTINGS)
    seekers = text[text.index("## Hiring now") : text.index("## Openings and expansions")]
    now = seekers[: seekers.index("## Jobs announced, hiring later")]
    pay = "$18 to $21 an hour, plus an additional $10 an hour for working on Sundays."
    assert f"**Trader Joe's (Camillus)**: {pay}" in now
    assert "**Micron Technology Inc. (Clay)**" in now  # its October 2026 job fair is recent
    assert "**Carvana**" not in now and "Interstate 81" not in now  # no hiring yet; a 2024 job fair
    assert "330 temporary construction jobs" in seekers
    assert "Trammell Crow" not in seekers


def test_building_section_skips_contracts_and_sales(nov2026, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    text, _ = render_newsletter(newsletter_input(nov2026), SETTINGS)
    building = text[text.index("## Projects and construction") : text.index("## Other news")]
    assert "Lotte" not in building and "SRC" not in building
    assert "### 🏗️ Approved or under construction" in building
    assert "Next step: Cor will apply for site approval of the hotel later in 2025." in building


def test_readable_names_and_dates():
    from cbw.prose import display_name, long_date

    names = ("TRADER JOE’S", "SRC, INC.", "NEW YORK BUS SALES", "THE CASTLE", "JMA WIRELESS")
    expected = ["Trader Joe's", "SRC, Inc.", "New York Bus Sales", "The Castle", "JMA Wireless"]
    assert [display_name(n) for n in names] == expected
    assert long_date("2026-11-23") == "November 23, 2026"


def test_figures_read_right(nov2026, monkeypatch):
    from dataclasses import replace

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    text, _ = render_newsletter(newsletter_input(nov2026), SETTINGS)
    building = text[text.index("## Projects and construction") : text.index("## Other news")]
    assert "**Fairfield Inn & Suites (Clay)**: $24.1 million project." in building  # the project, not its tax break
    longer = replace(SETTINGS, promises=replace(SETTINGS.promises, max_upcoming=10))
    full_list, _ = render_newsletter(newsletter_input(nov2026), longer)
    coming = full_list[full_list.index("## Coming up") : full_list.index("## Hiring now")]
    # Opened already; spring 2027 is when it reaches 75 employees, so the date reads "expected", not "opened".
    assert "Spring 2027: **Gradiant Corp. (Syracuse)**, expected." in coming
    short = text[text.index("## Coming up") : text.index("## Hiring now")]
    assert "- And " in short and "more in [the full report](report)." in short


def test_line_keeps_possessive_in_the_reports_sentence():
    from cbw.models import Entry, Section
    from cbw.newsletter.digest import line
    from cbw.newsletter.select import Item

    entry = Entry(
        "LOCKHEED MARTIN", "LOCKHEED MARTIN", Section.EXPANSIONS,
        "The Navy awarded LOCKHEED MARTIN'S plant in Salina a contract.", town="Salina",
        name_as_printed="LOCKHEED MARTIN'S",
    )  # fmt: skip
    assert line(Item(entry, "new"), (), "2026-11-23") == (
        "- **Lockheed Martin (Salina)**, 🆕 New\n\n"
        '  > "The Navy awarded Lockheed Martin\'s plant in Salina a contract."'
    )


def test_shortened_quote_links_to_the_full_entry():
    from cbw.models import Entry, Section
    from cbw.newsletter.digest import BRIEF_SENTENCE_CHARS, LineStyle, brief_bullet, line
    from cbw.newsletter.select import Item

    first = "Acme has announced a $13 million investment in its Salina plant " + "to make more widgets " * 10 + "."
    entry = Entry("ACME", "ACME", Section.EXPANSIONS, first + " It will train workers.", town="Salina")
    link = " [Read the full entry on Acme](acme.html)"
    item = Item(entry, "new", url="acme.html")
    assert line(item, (), "2026-11-23").endswith('..."' + link)  # cut: the link follows the "..."
    brief = brief_bullet("Project", item, (), LineStyle("2026-11-23"))
    assert brief.endswith('..."' + link) and len(brief.split("\n  > ")[1]) < BRIEF_SENTENCE_CHARS + len(link) + 3
    whole = Entry("ACME", "ACME", Section.EXPANSIONS, "Acme will train workers.", town="Salina")
    assert line(Item(whole, "new", url="acme.html"), (), "2026-11-23").endswith('> "Acme will train workers."')
    assert "Read DOL" not in line(Item(entry, "new"), (), "2026-11-23")  # no page, no link
    assert "Read DOL" not in LineStyle("2026-11-23", full=True).line(item, ())  # the full report quotes it all


def test_pay_premium_is_added_not_offered_instead():
    from conftest import make_entry

    from cbw.facts import extract_facts
    from cbw.prose import pay_phrase

    text = "Crew members will start at $18 to $21 an hour with an additional $10 an hour for working on Sundays."
    entry = make_entry("TJ", text)
    entry.facts = extract_facts(text, entry.section, "")
    assert pay_phrase(entry) == "pay of $18 to $21 an hour, plus an additional $10 an hour for working on Sundays"


def test_pay_premium_without_a_condition_stays_as_printed():
    from conftest import make_entry

    from cbw.facts import extract_facts
    from cbw.prose import pay_phrase

    text = "Workers earn $20 an hour, with an additional $2 an hour."
    entry = make_entry("SHOP", text)
    entry.facts = extract_facts(text, entry.section, "")
    assert pay_phrase(entry) == "pay of $20 an hour, plus an additional $2 an hour"


def test_layoffs_and_closings_split_with_no_cutoff(nov2026, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    text, _ = render_newsletter(newsletter_input(nov2026), full_report_settings(SETTINGS))
    section = text[text.index("## Layoffs and closings") : text.index("## Projects and construction")]
    layoffs = section[section.index("### 📉 Layoffs") : section.index("### 🚪 Closings")]
    closings = section[section.index("### 🚪 Closings") :]
    assert "**Novanta Corporation (North Syracuse)**" in layoffs  # upcoming
    assert "**Piedmont Airlines (Syracuse)**" in layoffs and "**FedEx (North Syracuse)**" in layoffs
    assert "**Fulton Thermal Corp. (Pulaski)**" in layoffs  # May 2025: no 90-day cutoff any more
    assert "**Maurer Funeral Home (Baldwinsville)**" in closings and "**CountryMax (Cicero)**" in closings
    assert "Rapid Response team" in section[: section.index("### 📉 Layoffs")]  # the help note stays with layoffs
    # A passed date shows on the warning line under the business, even though the quote gives it; the old list
    # of passed dates is gone.
    assert "**Crunch Fitness (DeWitt)**  \n  *⚠ Was expected September 18, 2026.*" in closings
    assert "Promised dates that have passed" not in text


def test_undated_event_sentence_joins_the_one_before():
    from conftest import make_entry

    from cbw.newsletter.sections import find_events

    entry = make_entry("X", "X held a job fair on June 5, 2026. The job fair was held at the CNY Works Career Center.")
    (event,) = find_events([entry], ("job fair",))
    assert event.iso == "2026-06-05" and event.text.endswith("CNY Works Career Center.")


def pickle_input():
    """Two small reports: one business moved its date, one changed wording only, two left."""
    from conftest import make_entry

    from cbw.models import Report

    def report(day, entries):
        return Report(day, day, "x", 1, entries)

    old = report("2024-12-19", [
        make_entry("PICKLE", "PICKLE will open in November 2024.", stage="opening_soon", expected_when="November 2024"),
        make_entry("CAFE", "CAFE opened two more locations.", stage="opened"),
        make_entry("BAGHDAD", "BAGHDAD will open January 30, 2024.", stage="opening_soon",
                   expected_when="January 30, 2024"),
        make_entry("NEXGEN", "NEXGEN closed its plant.", stage="closed"),
    ])  # fmt: skip
    new = report("2025-01-22", [
        make_entry("PICKLE", "PICKLE will open on January 9, 2025.", stage="opening_soon",
                   expected_when="January 9, 2025"),
        make_entry("CAFE", "CAFE opened two more stores.", stage="opened"),
        make_entry("ONSEMI", "ONSEMI bought the former NEXGEN plant.", stage="acquired"),
    ])  # fmt: skip
    return NewsletterInput(
        new, old, compare_reports(old, new), {}, SiteInfo("o/r"), "report", "pdf",
        profiles={"PICKLE": "pickle"}, previous_profiles={"NEXGEN": "nexgen"},
    )  # fmt: skip


def test_changes_are_named_in_their_section_and_wording_only_edits_are_counted(monkeypatch):
    from cbw.newsletter.digest import find_updates

    inp = pickle_input()
    updates = find_updates(inp, redline=True)
    assert updates.text == {"PICKLE": "Expected date moved from ~~November 2024~~ to **January 9, 2025**."}
    assert updates.wording_only == ["CAFE"]
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    text, _ = render_newsletter(inp, SETTINGS)
    page = "https://o.github.io/r/businesses"
    brief = text[text.index("## In 60 seconds") : text.index("## Openings and expansions")]
    change = f"- **Opening:** **[Pickle]({page}/pickle.html)**: Expected date moved from ~~November 2024~~ to"
    assert "**🔄 Updated**\n\n" + change in brief
    assert "- **Other news:** **Onsemi**" in brief  # new, and fits no section
    assert "*1 more business had wording changes only." in brief
    soon = text[text.index("### 🔜 Opening soon") : text.index("## Other news")]
    assert f"**🔄 Updated**\n\n- **[Pickle]({page}/pickle.html)**: Expected" in soon  # under its own section
    assert "**🟰 Unchanged:** Cafe." in text  # a wording-only edit is not listed as a change
    assert "Also changed" not in text


def test_off_the_list_names_what_left():
    from cbw.newsletter.config import full_report_settings
    from cbw.newsletter.digest import dropped_section

    inp = pickle_input()
    page = "https://o.github.io/r/businesses"
    dropped = "\n".join(dropped_section(inp, SETTINGS))
    assert dropped.startswith("## ➖ Off the list\n\n**❓ Never confirmed**\n\n")
    assert "- **Baghdad**: Last listed as opening soon, expected January 30, 2024." in dropped
    assert f"**🗄️ Happened, or old news:** [Nexgen]({page}/nexgen.html)." in dropped  # names only in the newsletter
    full = "\n".join(dropped_section(inp, full_report_settings(SETTINGS)))
    summary = f"**[Nexgen]({page}/nexgen.html)**: Last listed as closed. Now mentioned under **Onsemi**.</summary>"
    # The full report anchors each line that left, so a link can point to it.
    assert f'{OPEN_FOLD}<span id="entry-nexgen"></span>{summary}\n\n> "Nexgen closed its plant."' in full
    # On the website a fold has no space under it, so the title after one gets some.
    assert '<p style="margin-top: 1em"><strong>🗄️ Happened, or old news</strong></p>' in full


def test_old_news_names_are_cut_at_max_dropped():
    from dataclasses import replace

    from conftest import make_entry

    from cbw.models import Report
    from cbw.newsletter.config import full_report_settings
    from cbw.newsletter.digest import dropped_section

    old = Report("2024-12-19", "2024-12-19", "x", 1, [
        make_entry(name, f"{name} closed its store.", stage="closed") for name in ("ALPHA", "BETA", "GAMMA")
    ])  # fmt: skip
    new = Report("2025-01-22", "2025-01-22", "x", 1, [])
    inp = NewsletterInput(new, old, compare_reports(old, new), {}, SiteInfo("o/r"), "report", "pdf")
    settings = replace(SETTINGS, changes=replace(SETTINGS.changes, max_dropped=2))
    text = "\n".join(dropped_section(inp, settings))
    assert "**🗄️ Happened, or old news:** Alpha, Beta, and 1 more in [the full report](report)." in text
    full = "\n".join(dropped_section(inp, full_report_settings(settings)))
    assert "Gamma" in full  # the full report lists every one


@pytest.mark.parametrize(
    ("style", "expected"),
    [
        (
            "labels",
            [
                "**🆕 New**", "", '- **A (Clay)**\n\n  > "A opened."', "", "**🔄 Updated**", "",
                '- **B**: Now open.\n\n  > "B opened."', "", "**🟰 Unchanged:** C (Salina).",
            ],
        ),
        (
            "bullets",
            [
                "- **🆕 New**", "  - **A (Clay)**", "", '    > "A opened."', "- **🔄 Updated**",
                "  - **B**: Now open.", "", '    > "B opened."', "- **🟰 Unchanged:** C (Salina).",
            ],
        ),
    ],
)  # fmt: skip
def test_status_lines_put_changes_first_and_shorten_the_rest(style, expected):
    from conftest import make_entry

    from cbw.newsletter.config import StatusMarks
    from cbw.newsletter.digest import LineStyle, Updates, status_lines
    from cbw.newsletter.select import Item

    items = [
        Item(make_entry("C", "C is open.", town="Salina"), "listed"),
        Item(make_entry("A", "A opened.", town="Clay"), "new"),
        Item(make_entry("B", "B opened."), "updated"),
    ]
    updates = Updates(text={"B": "Now open."})
    style_ = LineStyle("2026-11-23", StatusMarks(style=style), updates)
    assert status_lines(items, (), style_, compare=True) == expected
    assert status_lines(items, (), style_, compare=False)[0] == '- **C (Salina)**\n\n  > "C is open."'
    full = status_lines(items, (), LineStyle("2026-11-23", StatusMarks(), updates, full=True), compare=True)
    # The report folds an unchanged business to one line that opens to the report's words.
    folded = OPEN_FOLD + '<span id="entry-c"></span>**C (Salina)**</summary>'
    assert folded + '\n\n> "C is open."\n\n</details>\n' in full


def test_limits_apply_per_status_and_finished_projects_move_to_openings():
    from dataclasses import replace

    from conftest import make_entry

    from cbw.newsletter.digest import Updates, blocks
    from cbw.newsletter.select import Item

    by_id = {a.id: a for a in SETTINGS.audiences}
    audience = replace(by_id["building"], max_new=1, max_updated=1, max_listed=1)
    items = [
        Item(make_entry(k, f"{k} is proposed.", stage="proposed"), status)
        for k, status in (("N1", "new"), ("N2", "new"), ("U1", "updated"), ("L1", "listed"), ("L2", "listed"))
    ]
    done = make_entry("DONE", "DONE completed its project.", stage="completed")
    items.append(Item(done, "updated"))
    updates = Updates(
        text={"U1": "x", "DONE": "Now complete."},
        previous={"DONE": make_entry("DONE", "DONE is building.", stage="under_construction")},
    )
    found = blocks(items, audience, SETTINGS, "2026-11-23", updates)
    assert [(b.title, [i.entry.key for i in b.items], b.hidden) for b in found] == [
        ("📝 Proposed or planned (watch for hearings)", ["N1", "U1", "L1"], 2),
    ]
    # A project that just finished is listed where finished things are, as an update.
    found = blocks([Item(done, "updated")], by_id["openings"], SETTINGS, "2026-11-23", updates)
    assert [(b.title, [i.entry.key for i in b.items]) for b in found] == [("✅ Open now", ["DONE"])]


def test_pitch_only_at_the_end(nov2026, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    text, _ = render_newsletter(newsletter_input(nov2026), SETTINGS)
    top, end = text.split("\n---\n")
    assert "[book a free 15-minute chat](https://cal.com/quinnm)" not in top  # the news comes first
    assert end.lstrip().startswith("**About this newsletter.**")
    assert "[book a free 15-minute chat](https://cal.com/quinnm)" in end


def test_site_footer_on_every_page(tmp_path):
    from cbw.site import write_layout
    from cbw.templates import markdown_links

    write_layout(tmp_path)
    assert "{% include pitch.html %}" in (tmp_path / "_layouts" / "default.html").read_text()
    footer = (tmp_path / "_includes" / "pitch.html").read_text()
    assert footer.startswith('<footer class="site-pitch"') and '<a href="https://cal.com/quinnm">' in footer
    made = 'Made by Q &amp; co. <a href="https://cal.com/quinnm">Book a time</a>.'
    assert markdown_links("Made by Q & co. [Book a time](https://cal.com/quinnm).") == made


def test_brief_groups_its_bullets_by_status():
    from cbw.newsletter.config import StatusMarks
    from cbw.newsletter.digest import _by_status

    picks = [("new", "- **Hiring:** A"), ("updated", "- **Opening:** B"), ("new", "- **Layoff:** C")]
    assert _by_status(picks, StatusMarks()) == [
        "", "**🆕 New**", "", "- **Hiring:** A", "- **Layoff:** C", "", "**🔄 Updated**", "",
        "- **Opening:** B",
    ]  # fmt: skip
    assert _by_status(picks, StatusMarks(style="bullets"))[:3] == [
        "- **🆕 New**",
        "  - **Hiring:** A",
        "  - **Layoff:** C",
    ]


def test_successor_matches_whole_names_only():
    from conftest import make_entry, make_report

    from cbw.newsletter.digest import _successor

    new = make_report("2026-12-17", [make_entry("CAFE", "CAFE serves drinkable yogurt."),
                                      make_entry("ONSEMI", "ONSEMI bought the former INKA plant.")])  # fmt: skip
    inp = NewsletterInput(new, None, compare_reports(None, new), {}, SiteInfo("o/r"), "report", "pdf")
    assert _successor(inp, make_entry("INKA", "INKA closed.")) == "Onsemi"
    lone = make_report("2026-12-17", [make_entry("CAFE", "CAFE serves drinkable yogurt.")])
    inp = NewsletterInput(lone, None, compare_reports(None, lone), {}, SiteInfo("o/r"), "report", "pdf")
    assert _successor(inp, make_entry("INKA", "INKA closed.")) == ""  # "drinkable" is not Inka


def test_every_cut_item_is_counted_in_and_n_more():
    from conftest import make_entry

    from cbw.newsletter.digest import _limited
    from cbw.newsletter.select import Item

    items = [Item(make_entry(f"U{n}", "x"), "updated") for n in range(3)] + [Item(make_entry("N", "x"), "new")]
    caps = {"new": 0, "updated": 1, "listed": 1}
    assert _limited(items, caps) == (items[:1], 3)  # no other part lists cut updates now


def test_report_order_contents_and_table_views(nov2026):
    from cbw.newsletter.config import ConfigError, full_report_settings, layout_parts
    from cbw.newsletter.digest import table_views_line
    from cbw.newsletter.render import CONTENTS_MARK, with_contents

    full = full_report_settings(SETTINGS)
    assert "promises" in SETTINGS.order and "promises" not in full.order  # {% if not full %} in the layout
    assert "businesses" in full.order and "businesses" not in SETTINGS.order  # {% if full %}
    assert full.order[full.order.index("rest") + 1] == "dropped"
    with pytest.raises(ConfigError, match="unknown parts"):
        layout_parts({"hiring"})  # the layout places sections this list doesn't have
    page = f"intro\n\n{CONTENTS_MARK}\n## One\n\n\n\n## Two, too\n## Three\n"
    contents = "**On this page:** [One](#one) · [Two, too](#two-too) · [Three](#three)"
    assert with_contents(page, True) == f"intro\n\n{contents}\n\n## One\n\n## Two, too\n## Three\n"
    assert with_contents(page, False) == "intro\n\n## One\n\n## Two, too\n## Three\n"
    # Headings that start with an emoji get ids without kramdown's leading "-", and the links use them.
    emoji = f"{CONTENTS_MARK}\n## One\n\n### ✅ Open now\n\n## Two\n\n## ➖ Off the list\n"
    with_ids = with_contents(emoji, True)
    assert "### ✅ Open now {#open-now}\n" in with_ids and "## ➖ Off the list {#off-the-list}\n" in with_ids
    assert "[➖ Off the list](#off-the-list)" in with_ids and "## One\n" in with_ids  # plain headings stay as they are
    assert "{#" not in with_contents(emoji, False)  # the newsletter is pasted elsewhere, which doesn't read {#id}
    inp = newsletter_input(nov2026)
    hiring, building = (next(a for a in full.audiences if a.id == i) for i in ("hiring", "building"))
    assert table_views_line(hiring.table_views, inp, SETTINGS) == []  # the newsletter has no table links
    views = table_views_line(hiring.table_views, inp, full)[0]
    assert "](../tables/2026-11-23.html?kind=Opening&pay=yes)" in views
    assert ") · [" in views and " | " not in views  # GitHub Pages reads "|" as a table
    # Several stages are joined with "|" (encoded), which the table reads as "any of these".
    assert "stage=Proposed%7CPlanned)" in table_views_line(building.table_views, inp, full)[0]


def test_report_lists_each_current_entry_once_and_leaves_old_news_to_the_table(nov2026, monkeypatch):
    from cbw.charts import is_recent
    from cbw.newsletter.render import render_report

    inp = newsletter_input(nov2026)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    report = render_report(inp, SETTINGS)
    left_out = []
    for entry in nov2026.entries:  # every current entry exactly once; old news only in the table
        count = report.count(f'<span id="{entry_anchor(entry)}"></span>')
        assert count == (1 if is_recent(entry, 2026, SETTINGS.charts.recent_years) else 0), entry.key
        left_out += [entry.key] * (count == 0)
    assert left_out == ["FELIX SCHOELLER NORTH AMERICA", "HART LYMAN COS", "THE CASTLE", "TRAMMELL CROW CO"]
    assert "## Everything else in this report" not in report
    assert "This page sorts the November 23, 2026 report" in report and "[How this works](#how-this-works)" in report
    assert "Browse the table" not in report
    projects = report[report.index("## Projects and construction") :]
    assert projects.split("\n")[4].startswith("**Search and sort these in a table:** [Approved or under construction]")


def test_gap_warning_names_the_dates():
    from conftest import make_entry, make_report

    from cbw.newsletter.digest import Updates, counts_sentence

    old = make_report("2025-01-22", [make_entry("A", "A opened.")])
    new = make_report("2026-11-23", [make_entry("A", "A opened.")])
    inp = NewsletterInput(new, old, compare_reports(old, new), {}, SiteInfo("o/r"), "report", "pdf")
    assert "missing the reports between January 22, 2025 and November 23, 2026" in counts_sentence(
        inp, Updates(), SETTINGS
    )


def test_calendar_page_links_names_and_fills_the_window(nov2026):
    from dataclasses import replace

    from cbw.charts import chart_page, label_links
    from cbw.newsletter.digest import find_updates
    from cbw.newsletter.timeline import calendar, date_marks

    inp = replace(newsletter_input(nov2026), profiles={"TRADER JOE": "trader-joe"})
    chart, info, image = calendar(inp, SETTINGS, find_updates(inp, True))
    spec = chart.to_dict()
    page = chart_page(spec, info, "lib.js", "table.html", "2026-11-23")
    assert info.fluid and "view.width = Math.max(240, document.documentElement.clientWidth" in page
    assert label_links(spec)["Trader Joe's (Camillus)"].endswith("/businesses/trader-joe.html")
    assert "TOWN_IN_LABEL.exec(label.textContent)" in page  # bold names, plain towns
    panels = {"data": {"values": [{"label": "Retail", "href": "a"}, {"label": "Retail", "href": "b"}]}}
    assert label_links(panels) == {}  # one label, two links: none is right
    assert 'const label = e.target.closest(".role-axis-label text");' in page
    saab = next(e for e in nov2026.entries if e.key == "SAAB")
    assert date_marks(saab, ("2026-11-23", "2028-12-31", "By the end of 2028"), "2026-11-23") == "Expected"
    novanta = next(e for e in nov2026.entries if e.key == "NOVANTA CORPORATION")
    assert date_marks(novanta, ("2027-03-31", "2027-03-31", "March 31, 2027"), "2026-11-23") == "Layoffs"


def test_promised_date_counts_as_passed_only_after_the_grace_period():
    """A date a few days old is not yet called a broken promise; one past the grace period is."""
    from cbw.dates import is_overdue
    from cbw.newsletter.config import PromiseSettings

    assert not is_overdue("2026-11-18", "2026-11-23")
    assert not is_overdue("2026-11-09", "2026-11-23")
    assert is_overdue("2026-11-08", "2026-11-23")
    assert is_overdue("2026-11-18", "2026-11-23", grace_days=0)
    assert not is_overdue("", "2026-11-23")
    assert PromiseSettings().grace_days == 14


def test_event_lines_put_the_date_first_and_name_the_business():
    """Upcoming, already held, and undated events, including one whose text does not name the business."""
    from conftest import make_entry

    from cbw.newsletter.sections import Event, _event_line

    e = make_entry("micron", "Micron will hold a job fair.", business="Micron")
    assert _event_line(Event(e, "march 3, 2027", "2027-03-03", "Micron will hold a job fair."), held=False) == (
        "- **March 3, 2027**: **Micron** will hold a job fair."
    )
    assert _event_line(Event(e, "October 21, 2026", "2026-10-21", "Micron held a job fair."), held=True) == (
        "- **October 21, 2026** (held): **Micron** held a job fair."
    )
    assert _event_line(Event(e, "", "", "A hearing is planned."), held=False) == (
        "- **Date not given:** A hearing is planned. (listed under **Micron**)"
    )


def test_a_passed_milestone_is_not_a_changed_date():
    from conftest import make_entry

    from cbw.changes import deltas

    text = "Construction should begin in March 2025 and be completed by November 2026."
    old = make_entry("HQ", text, expected_when="March 2025")  # the next date in January 2025
    new = make_entry("HQ", text, expected_when="November 2026")  # the next date in November 2026
    assert deltas(old, new) == []
    later = make_entry("HQ", text.replace("November 2026", "June 2027"), expected_when="June 2027")
    assert [(d.was, d.now) for d in deltas(old, later)] == [("November 2026", "June 2027")]  # same milestone


def test_calendar_groups_join_sections_and_keep_their_colors(nov2026):
    from cbw.charts import CLOSINGS_COLOR, LANE_COLORS
    from cbw.newsletter.digest import find_updates
    from cbw.newsletter.timeline import calendar, lane_order

    order = lane_order(SETTINGS)
    assert order == [
        "Job fairs and other events",
        "Hiring, openings, and expansions",
        "Layoffs and closings",
        "Projects",
        "Contracts, funding, and sales",
        "Other news with a date",
    ]  # a calendar group named like a section joins it
    inp = newsletter_input(nov2026)
    chart, _, _ = calendar(inp, SETTINGS, find_updates(inp, True))
    spec = str(chart.to_dict())
    assert f"'domain': {order}, 'range': {list(LANE_COLORS[: len(order)])}" in spec
    assert LANE_COLORS[order.index("Layoffs and closings")] == CLOSINGS_COLOR  # same color whichever groups appear


def test_calendar_draws_a_year_as_the_whole_year(nov2026):
    """ "In 2025" and "by 2025" are bars over all of 2025, not dots on December 31, which would read as exact days."""
    from cbw.newsletter.config import full_report_settings
    from cbw.newsletter.digest import find_updates
    from cbw.newsletter.timeline import all_pairs, dated_rows

    inp = newsletter_input(nov2026)
    pairs = all_pairs(inp, full_report_settings(SETTINGS), find_updates(inp, True), True)
    rows = {r["name"]: r for r in dated_rows(pairs)}  # before the window cut, which leaves 2025 out
    for name in ("Empire Polymer Solutions", "Marquardt Switches"):
        row = rows[name]
        assert (row["start"], row["end"], row["exact"]) == ("2025-01-01", "2025-12-31", False), name


def moved_aquarium(nov2026):
    """The November 2026 report, after one whose aquarium was due in summer 2026 rather than fall."""
    from dataclasses import replace

    old = [replace(e, text=e.text.replace("fall 2026", "summer 2026"), expected_when="summer 2026",
                   expected_date="2026-09-22") if e.key == "AQUARIUM" else e
           for e in nov2026.entries]  # fmt: skip
    before = replace(nov2026, report_id="2026-06-01", report_date="2026-06-01", entries=old)
    tracks = {t.latest.key: t for t in track_businesses([before, nov2026])}
    site = SiteInfo("owner/repo")
    return NewsletterInput(nov2026, before, compare_reports(before, nov2026), tracks, site, "report", "pdf")


def test_calendar_shows_where_a_moved_date_was(nov2026):
    """A moved date keeps its old span for a gray outline, says so in words, and loses the outline off the image."""
    from cbw.newsletter.digest import find_updates
    from cbw.newsletter.timeline import calendar, clipped, site_rows

    inp = moved_aquarium(nov2026)
    rows = site_rows(inp, SETTINGS, find_updates(inp, True))
    aquarium = next(r for r in rows if r["name"] == "Aquarium")
    assert aquarium["status"] == "moved, was summer 2026"
    assert aquarium["description"] == "Aquarium (Syracuse), Proposed: Fall 2026, moved, was summer 2026."
    assert (aquarium["was_start"], aquarium["was_end"], aquarium["was_exact"]) == ("2026-06-21", "2026-09-22", False)
    assert aquarium["was_report"] == "June 1, 2026"
    assert sum(1 for r in rows if r.get("ghost")) == 1  # nothing else moved
    assert clipped(aquarium, "2026-09-01", "2027-01-01")["was_start"] == "2026-09-01"
    assert not clipped(aquarium, "2026-10-01", "2027-01-01")["ghost"]  # old date outside the image
    chart, info, _ = calendar(inp, SETTINGS, find_updates(inp, True))
    spec = str(chart.to_dict())
    assert "Gray dashed outline and arrow: the date in the report of Jun 1, 2026, and where it moved." in spec
    assert "'strokeDash': [4, 3]" in spec and "triangle-right" in spec
    line = "Hiring, openings, and expansions: Aquarium (Syracuse), Proposed: Fall 2026, moved, was summer 2026."
    assert line in info.lines


def test_only_long_unchanged_businesses_get_a_warning_newest_first():
    from conftest import make_entry, make_report

    from cbw.knowledge import track_businesses
    from cbw.newsletter.config import StatusMarks
    from cbw.newsletter.digest import LineStyle, Updates, status_lines
    from cbw.newsletter.select import Item

    old = make_entry("OLD", "OLD will open in Clay.", town="Clay")
    recent = make_entry("RECENT", "RECENT will open in Salina.", town="Salina")
    reports = [
        make_report("2024-12-19", [old]),
        make_report("2026-11-23", [old, recent]),
        make_report("2026-12-14", [old, recent]),
    ]
    tracks = {t.latest.key: t for t in track_businesses(reports)}
    items = [Item(e, "listed", tracks[e.key]) for e in (old, recent)]
    items.sort(key=lambda i: i.since_order)  # as `_ordered` and the full report's last list do
    style = LineStyle("2026-12-14", StatusMarks(), Updates())
    # Unchanged under a year ([promises] stale_days, 365): no date. Over a year: a warning.
    assert status_lines(items, (), style, compare=True) == [
        "**🟰 Unchanged:** Recent (Salina), Old (Clay, ⚠ unchanged since December 19, 2024)."
    ]
    full = status_lines(items, (), LineStyle("2026-12-14", StatusMarks(), Updates(), full=True), compare=True)
    # The warning shows under the name without opening the fold; only DOL's words are folded.
    note = (
        '**Old (Clay)**<br>*⚠ Unchanged since the report of December 19, 2024.*</summary>\n\n> "Old will open in Clay."'
    )
    assert note in full[-1]
    assert "Recent (Salina)**</summary>" in full[-2]
    assert Item(old, "new", tracks["OLD"]).since == ""  # only unchanged businesses get a date


def test_layout_notes_show_under_their_section_only_when_it_shows(nov2026, monkeypatch):
    from dataclasses import replace

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    text, _ = render_newsletter(newsletter_input(nov2026), SETTINGS)
    layoffs = text[text.index("## Layoffs and closings") :]
    assert layoffs.startswith("## Layoffs and closings\n\n*Businesses that are cutting jobs or closing for good.")
    assert "\n\nLaid off or about to be?" in layoffs[: layoffs.index("###")]
    no_layoffs = replace(SETTINGS, audiences=tuple(a for a in SETTINGS.audiences if a.id != "cutting"))
    text, _ = render_newsletter(newsletter_input(nov2026), no_layoffs)
    assert "## Layoffs" not in text and "Laid off or about to be?" not in text and "\n\n\n" not in text
