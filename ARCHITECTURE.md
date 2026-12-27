# Architecture

How CNY Business Watch works under the hood, from the outside in. The [README](README.md#how-it-works) covers the first two levels: the system in its world (level 1) and its moving parts (level 2). This page goes further:

- **Level 3, components:** the Python modules inside the pipeline and what each does.
- **Level 4, code:** the data types every stage passes along.
- **A run, step by step:** what happens when DOL posts a new report.

The levels follow the [C4 model](https://c4model.com/). Each diagram has a text explanation under it, so nothing here depends on seeing the picture.

## Level 3: components of the pipeline

`pipeline.py` is a small command line with four commands (`fetch`, `inbox`, `build`, `newsletter`). Everything it runs lives in the `cbw` package, one module per job, in this order:

```mermaid
flowchart TB
    accTitle: Level 3, components of the pipeline
    accDescr: The modules of the cbw package, one row per stage, in order. Ingest fetches and archives the PDF. Parse turns it into a Report of entries and fills in each entry's fields. Check holds back a bad parse. Analyze compares reports and follows businesses. Publish writes the report, charts, table, CSV, site, profiles, and graph. Newsletter picks entries, asks OpenRouter for paragraphs, checks them, and writes the draft. Plain-text settings steer parsing, publishing, and the newsletter, and templates hold the wording and layout of the website and the newsletter. Publishing also uses the newsletter's wording code.

    subgraph ingest["1 · Ingest"]
        direction LR
        fetch["fetch.py<br/>download the PDF"] --> archive["archive.py<br/>keep it only if new<br/>(file or text)"]
    end

    subgraph parse["2 · Parse"]
        direction LR
        parsepy["parse.py<br/>runs this stage"] --> layout["layout.py<br/>word positions<br/>to paragraphs"] --> entries["entries.py<br/>paragraphs to entries"]
        entries --> fill["fills in each entry:<br/>extract.py · business, town, address<br/>facts.py + nlp.py · numbers (spaCy)<br/>events.py · stage, reason<br/>categories.py · industry<br/>dates.py · dates, overdue promises"]
    end

    subgraph check["3 · Check"]
        checks["checks.py<br/>hold back a bad parse"]
    end

    subgraph analyze["4 · Analyze"]
        direction LR
        compare["compare.py<br/>new, changed, renamed,<br/>removed"] --> knowledge["knowledge.py<br/>each business's<br/>history"]
        changes["changes.py<br/>what changed,<br/>fact by fact"]
        stats["stats.py<br/>counts"]
    end

    subgraph publish["5 · Publish"]
        outputs["writes site/ and data/:<br/>maintainers.py · maintainers' notes<br/>charts.py · charts with drill-down<br/>table.py · searchable tables<br/>history.py · entries.csv<br/>site.py · home page, About, RSS<br/>knowledge.py · profiles, graph, llms.txt<br/>templates.py · fills in templates/<br/>prose.py · plain-English names, dates, pay"]
    end

    subgraph letter["6 · Newsletter"]
        direction LR
        select["newsletter/select.py, digest.py,<br/>sections.py, timeline.py<br/>pick entries and word them;<br/>also the full report"] --> writer["writer.py + openrouter.py<br/>AI paragraphs, checked<br/>(off by default)"] --> render["render.py<br/>the draft"]
    end

    settings[("Plain-text settings<br/>config/ (TOML files and prompts/) · templates/")]

    ingest --> parse --> check --> analyze
    analyze --> publish
    analyze --> letter
    settings -. "word lists" .-> parse
    settings -. "chart and site settings, page templates" .-> publish
    settings -. "audiences, prompts, templates" .-> letter
    letter -. "table.py uses select.py" .-> publish

    classDef default fill:#ffffff,stroke:#1b64be,color:#191919
    classDef store fill:#eef4fc,stroke:#1b64be,color:#191919
    class settings store
```

In words:

1. **Ingest.** `fetch.py` downloads the PDF from DOL's page. `archive.py` checks it is the report, compares its file and its text with every archived report (fingerprints are cached in `archive/fingerprints.json`), and stores it only if it is new.
2. **Parse.** `parse.py` drives the rest. `layout.py` reads the two-column PDF by word position into paragraphs. `entries.py` groups paragraphs into entries, joins entries split across columns, and fills in each one using `extract.py`, `facts.py` (spaCy finds the noun each number counts and the verb governing it), `events.py`, `categories.py`, and `dates.py`.
3. **Check.** `checks.py` holds back a report that parsed badly, including one with any figure or date not word for word in its paragraph, so it never reaches a report, the site, or the newsletter.
4. **Analyze.** `compare.py` matches entries to the previous report by key, then by text, so renamed entries count as changed. `knowledge.py` chains those matches into each business's history. `changes.py` says, fact by fact, what changed in a business between two reports.
5. **Publish.** The full report page, charts, searchable table, `entries.csv`, home page, RSS feed, business profiles, knowledge graph, and `llms.txt`. `config/newsletter.toml` sets the charts' windows and the site's links, so `build` reads it too. `table.py` borrows wording from `newsletter/select.py`, so the table and the newsletter describe an entry the same way.
6. **Newsletter.** `select.py` and `sections.py` choose and word each section's entries; `timeline.py` builds the calendar's rows. When `[llm] enabled` is true and a section asks for one, `writer.py` asks free models through `openrouter.py` for a short paragraph and rejects any that uses a number or name not in the data. It is off by default. `render.py` assembles the draft from `templates/newsletter/layout.md`, which holds the newsletter's own words and places each part.

Plain-text settings steer most of this, so new wording or a new audience needs no code change: `config/facts.toml`, `events.toml`, `categories.toml`, `places.toml`, `names.toml`, `config/newsletter.toml`, the templates in `templates/` (the wording and layout of the website and the newsletter), and `config/prompts/`.

### Every module

| Module | Job |
|---|---|
| `cbw/models.py` | The data types every stage passes along (`Report`, `Entry`, `Fact`, `DateMention`, `Section`) and their JSON layout |
| `cbw/fetch.py` | Download the PDF from DOL, with retries |
| `cbw/archive.py` | Validate it and store it as `archive/<update-date>.pdf`, unless the same file or text is already archived |
| `cbw/layout.py` | PDF word positions to paragraphs in reading order |
| `cbw/entries.py` | Paragraphs to entries, joining entries split across columns; fills in each entry |
| `cbw/extract.py` | Business (with `config/names.toml` corrections), county, town, addresses, union |
| `cbw/nlp.py` | Loads spaCy's English model once |
| `cbw/facts.py` | Every number in an entry, what it counts, and the words the parse ties to it |
| `cbw/categories.py` | Industry category |
| `cbw/events.py` | Stage and stated reason |
| `cbw/dates.py` | Promised dates (the next one ahead of the report), event dates, and overdue promises |
| `cbw/parse.py` | One PDF to a `Report` |
| `cbw/checks.py` | Sanity checks that hold back a bad parse, including any figure not in the report's words; figures picked from several, for the draft's notes |
| `cbw/compare.py` | Added, removed, changed, renamed, and moved entries; `updated` (a fact changed) and `reworded` (wording only), the one source for every "updated" count |
| `cbw/stats.py` | Counts for the RSS feed's one-line summary of each report |
| `cbw/prose.py` | Plain English from parsed data: readable names, dates, places, and pay |
| `cbw/maintainers.py` | Maintainers' notes per report: unlabeled numbers and parser warnings |
| `cbw/changes.py` | What changed in a business between two reports, fact by fact, in plain words; word-level diffs |
| `cbw/history.py` | `site/data/entries.csv` across all reports, one row per business from `track_businesses` |
| `cbw/site.py` | GitHub Pages home page (`write_home`), About page (`about_markdown`), and RSS feed |
| `cbw/templates.py` | Fills in the templates in `templates/` (`render`), and gives the newsletter its fixed sentences (`say`, from `templates/newsletter/sentences.md`), and reads which parts a template places (`parts`); the wording and layout of every page and of the newsletter live there |
| `cbw/charts.py` | Accessible charts (the calendar and `businesses`) with drill-down links: PNG and interactive HTML |
| `cbw/table.py` | Searchable, sortable table of every entry per report, of every business across reports (the business profiles' index), and of all reports (`write_reports_table`) |
| `cbw/knowledge.py` | Business histories, profile pages (description, key facts, latest entry, timeline, history), graph, and `llms.txt` |
| `cbw/newsletter/config.py` | Reads and checks `config/newsletter.toml` |
| `cbw/newsletter/select.py` | Picks, ranks (`Ranker`), and formats each audience's entries |
| `cbw/newsletter/digest.py` | One line per business, subsections, "In 60 seconds", "Other news", "Off the list", and the full report's links to the filtered table |
| `cbw/newsletter/timeline.py` | The calendar chart's rows, from the sections' own items, with each moved date's old span (`with_move`, using `cbw.changes.date_moved`); also each business page's timeline rows and chart (`business_rows`, `business_chart`), from the same functions |
| `cbw/newsletter/sections.py` | Events and coming up, and what a future date marks (`future_mark`, shared with the calendar) |
| `cbw/newsletter/openrouter.py` | Lists free models and calls them |
| `cbw/newsletter/writer.py` | Asks for paragraphs and rejects ones that break the rules |
| `cbw/newsletter/render.py` | Assembles the draft from `templates/newsletter/layout.md`, building each part it places in its order, and the chart gallery |
| `pipeline.py` | Command line that wires them together |

### Files each module opens

Every file or folder a module opens, and during which `pipeline.py` command. `tests/test_pipeline.py` runs `build` and `newsletter` while recording every file opened, and fails if this table and the run disagree, either way. Rows for `fetch` and `inbox`, and rows with a condition, aren't exercised by that run, so the test only checks that the file and module exist. Reads of a folder by a module that also writes it (to skip unchanged files) are left out.

| File or folder | Module | Reads or writes | During |
|---|---|---|---|
| `config/business_metadata.toml` | `cbw/knowledge.py` | reads | `build` |
| `config/categories.toml` | `cbw/categories.py` | reads | `build` |
| `config/events.toml` | `cbw/events.py` | reads | `build` |
| `config/facts.toml` | `cbw/facts.py` | reads | `build` |
| `config/names.toml` | `cbw/extract.py` | reads | `build` |
| `config/names.toml` | `cbw/prose.py` | reads | `build` |
| `config/places.toml` | `cbw/extract.py` | reads | `build` |
| `config/newsletter.toml` | `cbw/newsletter/config.py` | reads | `build`, `newsletter` |
| `config/prompts/` | `cbw/newsletter/config.py` | reads | `newsletter`, when AI paragraphs are on |
| `templates/` | `cbw/templates.py` | reads | `build`, `newsletter` |
| `archive/` | `cbw/parse.py` | reads | `build`, `newsletter` |
| `archive/` | `cbw/archive.py` | reads | `fetch`, `inbox` |
| `archive/` | `cbw/archive.py` | writes | `fetch`, `inbox` |
| `inbox/` | `pipeline.py` | reads | `inbox` |
| `data/` | `pipeline.py` | writes | `build`, `newsletter` |
| `data/` | `pipeline.py` | reads | `images` |
| `data/` | `cbw/knowledge.py` | writes | `build` |
| `site/` | `pipeline.py` | writes | `build` |
| `site/` | `cbw/charts.py` | writes | `build`, `images` |
| `site/` | `cbw/history.py` | writes | `build` |
| `site/` | `cbw/knowledge.py` | writes | `build` |
| `site/` | `cbw/site.py` | writes | `build` |
| `site/` | `cbw/table.py` | writes | `build` |
| `newsletter/` | `cbw/newsletter/render.py` | writes | `newsletter` |
| `newsletter-notes.md` | `pipeline.py` | writes | `newsletter` |
| `problems.md` | `pipeline.py` | writes | `inbox`, `build`, `newsletter`, when something needs a person |

## Level 4: the data every stage passes along

Stages hand each other typed objects, defined mostly in `cbw/models.py`. Only `to_dict` and `from_dict` know the JSON layout in `data/reports/*.json`.

```mermaid
classDiagram
    accTitle: Level 4, the main data types
    accDescr: A Report holds many Entries; each Entry holds many Facts and DateMentions and belongs to one Section. A Comparison relates two Reports. A Track follows one business through many Appearances, each pairing a Report with an Entry. ChartContext builds ChartInfo objects. Settings holds Audiences and chart settings.

    class Report {
        report_id: str
        report_date: str
        report_month: str
        entries: list~Entry~
        warnings: list~str~
        in_section(section)
        by_key()
    }
    class Entry {
        key: str
        business_id: str
        business: str
        name_as_printed: str
        section: Section
        text: str
        town, county, category: str
        stage, reason: str
        expected_date, event_date: str
        workers_affected: int
        dates: list~DateMention~
        facts: list~Fact~
    }
    class DateMention {
        kind: str
        when, date, start: str
        sentence: str
    }
    class Fact {
        kind: str
        value: float
        value_max: float
        qualifier, unit, verb: str
        phrase, sentence: str
    }
    class Section {
        <<enumeration>>
        EXPANSIONS
        LAYOFFS
        LABOR_DISPUTES
    }
    class Comparison {
        baseline: bool
        added, removed: list~str~
        changed, updated, reworded: list~str~
        moved, renamed: list~str~
        matches: dict
    }
    class Track {
        slug: str
        appearances: list~Appearance~
        first_seen, last_seen
    }
    class Appearance {
        report: Report
        entry: Entry
    }
    class ChartContext {
        reports: list~Report~
        comparison: Comparison
        profiles: dict
        table_url()
        profile_url(entry)
    }
    class ChartInfo {
        name, title, alt: str
        lines: list~str~
        files: dict
        spec: dict
    }
    class Settings {
        audiences: list~Audience~
        charts: ChartSettings
        llm: LlmSettings
        order: list~str~
    }

    Report "1" *-- "many" Entry
    Entry "1" *-- "many" Fact
    Entry "1" *-- "many" DateMention
    Entry --> Section
    Comparison ..> Report : compares two
    Track "1" *-- "many" Appearance
    Appearance --> Report
    Appearance --> Entry
    ChartContext ..> ChartInfo : builds
    Settings ..> ChartContext : chart filters
```

In words:

- An **Report** is one parsed PDF. It holds **Entries**, one per business paragraph, each in a **Section** (expansions, layoffs, or labor disputes).
- An **Entry** keeps its text and everything pulled from it. `business` is the name to show; `name_as_printed` is exactly what DOL printed, and the `key` comes from it, so name corrections never break matching or move a profile page. `business_id` is the business's **Track** slug, set once the reports are linked, so the data names each business the same way in every report.
- A **Fact** is one number with what it counts: a kind (new jobs, jobs lost, money, pay, square feet, ...), its value or range, and the phrase and sentence it came from.
- A **DateMention** is one date in an entry: as printed, the first and last day of its period, the sentence, and whether it is a promise ("will open in spring 2027") or a date stated ("opened on May 8, 2025"). An entry's `expected_date` and `event_date` are the two dates the pipeline picks to show.
- A missing value is `None`, which the JSON stores as `null`, never `""`. Templates print `None` as nothing.
- A **Comparison** says how a report differs from the one before it. `updated` lists entries where a fact changed and `reworded` those where only the wording did; `updated` is the one source for every "updated" count. `matches` pairs current keys with previous ones, including renames.
- A **Track** follows one business across reports; each **Appearance** pairs a report with that business's entry. Tracks become profile pages and the graph.
- **ChartContext** holds what charts are built from, including the links for drill-down; each chart comes back as a **ChartInfo** with its words (title, alt text, numbers as sentences) and files.
- **Settings** is `config/newsletter.toml`, read and checked: audiences, chart choices, and AI model settings, plus the order of the newsletter's parts, read from `templates/newsletter/layout.md` (the full report's order can differ where the layout tests `full`).

Field definitions for the published JSON and CSV are in [site/DATA.md](site/DATA.md).

## A run, step by step

What happens when DOL posts a new report:

```mermaid
sequenceDiagram
    accTitle: A scheduled run that finds a new report
    accDescr: The Watch workflow downloads the PDF from DOL, archives it, runs the tests, rebuilds every report, writes the newsletter draft (with paragraphs from OpenRouter only when AI paragraphs are on), commits everything, and opens an issue with the draft. The Publish site workflow then builds and deploys the site. The maintainer gets the issue by email, pastes the draft into Substack, and publishes it.

    autonumber
    participant Cron as GitHub schedule
    participant Watch as Watch DOL report<br/>(watch.yml)
    participant DOL as NYS DOL website
    participant OR as OpenRouter
    participant Repo as Repository (main)
    participant Pages as Publish site<br/>(pages.yml)
    participant You as Maintainer
    participant Sub as Substack

    Cron->>Watch: weekday afternoons, twice
    Watch->>Watch: pipeline.py inbox (PDFs uploaded by hand)
    Watch->>DOL: pipeline.py fetch
    DOL-->>Watch: current PDF
    Watch->>Watch: archive it if its file and text are new
    Watch->>Watch: pytest, all but tests/test_pipeline.py (stop if the parser is broken)
    Watch->>Watch: pipeline.py build: parse every report, check, compare, publish
    opt AI paragraphs on ([llm] enabled, off by default)
        Watch->>OR: pipeline.py newsletter: list free models, ask for paragraphs
        OR-->>Watch: paragraphs (any with unknown numbers or names are rejected)
    end
    Watch->>Watch: pytest tests/test_pipeline.py (a fresh run matches what was written)
    Watch->>Repo: commit archive/, inbox/, data/, site/, newsletter/
    Watch->>You: issue "Newsletter draft: date" (by email)
    Repo->>Pages: after the watch run finishes
    Pages->>Pages: pipeline.py images: draw business timeline images
    Pages->>Pages: Jekyll builds site/
    Pages-->>You: site updated on GitHub Pages
    You->>Sub: paste the draft, review, publish
```

In words:

1. The **Watch DOL report** workflow runs twice each weekday afternoon. It first archives any PDF uploaded by hand to `inbox/`, then downloads the current PDF.
2. If the PDF's file and text are both new, it is archived. Otherwise the run ends, quietly.
3. The tests run. If they fail, the run stops before publishing anything, and GitHub marks it as failed (by default, GitHub emails you about failed scheduled runs).
4. `pipeline.py build` re-parses every archived report from scratch, holds back any that fail the checks, compares each with the one before, and rewrites `data/` and `site/`. A correction to a config file therefore reaches every past report at once. Files are written only when they change.
5. `pipeline.py newsletter` writes the draft. Lists and figures come straight from the data. Free models write the short paragraphs, and each paragraph is checked; without a working model the draft still goes out, without them.
6. The workflow commits, then opens a **"Newsletter draft"** issue, which GitHub emails to you.
7. The **Publish site** workflow starts when the watch run finishes. `pipeline.py images` draws each business's timeline image from the spec `build` saved beside its page (`site/charts/businesses/<slug>.image.json`); these images are never committed, since every report would add a new copy of all of them. Then it deploys `site/` to GitHub Pages.
8. You paste the draft into Substack, review it, and publish.

A page template edited on `main` takes a shorter path. The **Rebuild site** workflow runs `pipeline.py build` and the tests, commits the new `data/` and `site/`, and **Publish site** follows. Newsletter templates are not part of this.

If anything needs a person (a failed download, a rejected upload, a report that failed the checks, or no new report for 45 days), the workflow opens an issue saying what and why. See [What needs you, and when](README.md#what-needs-you-and-when).
