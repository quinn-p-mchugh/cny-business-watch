# CNY Business Watch

An open archive of NYS DOL's **Central New York Expansions, Contractions and Labor Disputes** report, a plain record of what changed between reports, and a ready-to-paste newsletter for each new report. It covers who is opening, expanding, closing, and laying off in Cayuga, Cortland, Madison, Onondaga, and Oswego counties.

DOL's report page shows only the current report. This repo keeps every one.

## What it does

A GitHub Actions workflow runs twice each weekday afternoon:

1. **Fetch** the current PDF from [DOL's report page](https://dol.ny.gov/statistics-central-ny-expansions-contractions-and-labor-disputes). If it matches an archived file, stop.
2. **Archive** a new PDF as `archive/<latest-update-date>.pdf`.
3. **Parse** every archived report into entries in `data/reports/*.json`: business, section, town, county, street addresses, industry, WARN notices, unions, promised dates, and every number in the text with what it counts (new jobs, jobs lost, pay, dollars, square feet, and so on).
4. **Check** each report looks sane. One that does not (far too few entries, an empty section) is held back and an issue is opened, so a broken parse is never published.
5. **Compare** each report with the one before it: new, removed, changed, and renamed entries (with a word-level diff), section moves, county counts, the stated-layoff total, and promises whose date has passed.
6. **Publish** a GitHub Pages site in `site/`: a report per report, charts, a searchable table, business profiles, a cumulative `entries.csv`, and an RSS feed, plus a knowledge graph in `data/`.
7. **Draft the newsletter** for the newest report in `newsletter/`, and open an issue containing it, so it arrives by email ready to paste into Substack. Older reports added later (a backfill) are archived and published on the site but get no draft.

The facts and lists come only from DOL's own wording. AI-written summary paragraphs are off by default. When turned on, a free AI model writes just those short paragraphs, and the workflow throws out any paragraph that uses a number not in the report. Without an AI key, or if every model fails, the draft goes out without them.

## How it works

Two diagrams, from the outside in. [ARCHITECTURE.md](ARCHITECTURE.md) continues with the code's components, its data types, and a run step by step. The levels follow the [C4 model](https://c4model.com/).

### Level 1: the system and the people and services around it

```mermaid
flowchart LR
    accTitle: Level 1, system context
    accDescr: NYS DOL publishes the report PDF. CNY Business Watch, running on GitHub, archives and analyzes it, can ask OpenRouter's free AI models for short paragraphs (off by default), and publishes a website and a newsletter draft. The maintainer gets the draft by email and posts it to Substack, which sends it to readers. Readers also use the website. Contributors change code and settings through GitHub.

    dol["NYS Department of Labor<br/><i>publishes the report PDF<br/>on its website</i>"]:::external
    system["<b>CNY Business Watch</b><br/><i>archives every report, finds what<br/>changed, publishes a site, and drafts<br/>the newsletter; runs on GitHub</i>"]:::system
    ai["OpenRouter<br/><i>optional, off by default:<br/>free AI models write<br/>short paragraphs only</i>"]:::external
    you(["Maintainer<br/><i>reviews and sends<br/>each issue</i>"]):::person
    substack["Substack<br/><i>emails the newsletter</i>"]:::external
    readers(["Readers<br/><i>job seekers, recruiters, real estate,<br/>contractors, businesses, career centers</i>"]):::person
    contrib(["Contributors<br/><i>improve code and<br/>word lists</i>"]):::person

    dol -- "PDF, downloaded twice<br/>each weekday" --> system
    system -- "report facts" --> ai
    ai -- "paragraphs, checked<br/>before use" --> system
    system -- "draft, as a GitHub<br/>issue email" --> you
    you -- "paste and publish" --> substack
    substack -- "newsletter" --> readers
    system -- "website: reports, charts,<br/>table, profiles, data" --> readers
    contrib -- "pull requests" --> system

    classDef system fill:#1b64be,stroke:#0e3d7e,color:#ffffff
    classDef external fill:#666666,stroke:#3d3d3d,color:#ffffff
    classDef person fill:#0e3d7e,stroke:#0b2a57,color:#ffffff
```

In words: the system downloads DOL's PDF, works out what changed, and publishes two things. One is a **website** anyone can browse. The other is a **newsletter draft** it emails to you as a GitHub issue; you paste it into Substack, which sends it to subscribers. Free AI models can write short summary paragraphs (off by default), and any paragraph using a number or name not in the report is thrown out.

### Level 2: the moving parts

```mermaid
flowchart TB
    accTitle: Level 2, containers
    accDescr: Four GitHub Actions workflows run the pipeline. Watch DOL report runs the pipeline command line on a schedule, reading DOL's site, the archive, and the settings, calling OpenRouter, writing data, site, and drafts back to the repository, and opening issues. Rebuild site runs the pipeline after a page template is edited and commits the result. Publish site deploys the site folder to GitHub Pages after each watch or rebuild run. CI tests pull requests. The repository holds the archived PDFs, parsed data, site files, drafts, and plain-text settings.

    subgraph github["GitHub"]
        direction TB
        subgraph actions["GitHub Actions"]
            watch["<b>Watch DOL report</b><br/>watch.yml<br/><i>weekday afternoons, twice</i>"]:::container
            publish["<b>Publish site</b><br/>pages.yml<br/><i>after each watch or rebuild run</i>"]:::container
            rebuild["<b>Rebuild site</b><br/>rebuild.yml<br/><i>after a template edit</i>"]:::container
            ci["<b>CI</b><br/>ci.yml<br/><i>tests every pull request</i>"]:::container
        end
        cli["<b>pipeline.py</b><br/>Python command line:<br/>fetch, inbox, build, newsletter<br/><i>package: cbw/</i>"]:::container
        subgraph repo["Repository files"]
            direction LR
            archive[("archive/<br/>DOL's PDFs")]:::store
            config[("config/, templates/<br/>plain-text settings")]:::store
            data[("data/<br/>parsed reports,<br/>knowledge graph")]:::store
            site[("site/<br/>the website: reports, charts,<br/>table, profiles, CSV, RSS")]:::store
            drafts[("newsletter/<br/>drafts")]:::store
        end
        issues["Issues<br/><i>drafts and problems,<br/>emailed to you</i>"]:::container
        pages["GitHub Pages<br/><i>the public site</i>"]:::container
    end

    dol["NYS DOL website"]:::external
    ai["OpenRouter API"]:::external

    watch -- runs --> cli
    rebuild -- runs --> cli
    cli -- "download" --> dol
    cli -- "paragraphs" --> ai
    cli -- "reads" --> archive & config
    cli -- "writes" --> archive & data & site & drafts
    watch -- "commits, then opens" --> issues
    publish -- "builds site/ and deploys" --> pages
    ci -- "runs tests on" --> cli

    classDef container fill:#1b64be,stroke:#0e3d7e,color:#ffffff
    classDef store fill:#ffffff,stroke:#1b64be,color:#191919
    classDef external fill:#666666,stroke:#3d3d3d,color:#ffffff
```

In words:

- **Watch DOL report** (`.github/workflows/watch.yml`) runs the `pipeline.py` command line: `inbox` and `fetch` to archive a new PDF, `build` to re-parse every report and rewrite the data and site, and `newsletter` to write the draft. It commits the results and opens issues.
- **Publish site** (`.github/workflows/pages.yml`) deploys `site/` to GitHub Pages after each watch or rebuild run.
- **Rebuild site** (`.github/workflows/rebuild.yml`) runs `build` and the tests after a page template is edited on `main`, then commits the new `data/` and `site/`. Newsletter templates (`templates/newsletter/`) are left out; rebuild those by hand.
- **CI** (`.github/workflows/ci.yml`) runs the tests and lint on every pull request.
- **The repository** is the only storage. `archive/` holds DOL's PDFs, the source of everything else. `data/` and `site/` are rebuilt from the PDFs on every build. `config/` (including `newsletter.toml` and the AI prompts in `prompts/`) and `templates/` are plain-text settings anyone can edit on GitHub.

## What the newsletter contains

A scannable guide built around what changed since the last report, in this order by default; `templates/newsletter/layout.md` sets the order, and holds the newsletter's own words. Each business starts with its name and town in bold, "**Carvana (Cicero)**", then what changed, the figures a reader acts on (pay, jobs, workers affected, dollars), and a date or next step. DOL's own first sentence is quoted directly under it, in quote marks, inside the same bullet; when that is not the whole paragraph, the quote ends with a link to the business's page, "Read DOL's full entry on Carvana".

1. **In 60 seconds:** how many businesses are new, updated, and off the list since the last report, then every new business and the biggest updates (up to `brief_items`), grouped under "🆕 New" and "🔄 Updated", each labeled with the section it is in ("Hiring", "Opening", "Layoff or closing") and with its figures and DOL's first sentence. On a first report, with nothing to compare, it gives the top item of each section instead.
2. **Timeline:** "What's happening when", a calendar of every dated entry, with a today line. Rows are grouped like the sections (job fairs; hiring, openings, and expansions; layoffs and closings; projects); entries no section shows are grouped by stage (`[charts.calendar_groups]`). Openings and expansions join the hiring group, earlier layoffs and closings join the layoffs group, and other projects join the projects group, sorted by date, because a calendar group with a section's title joins that section's group. The rest go under contracts and sales, or other news with a date. Each group keeps its color from report to report. Each row says what its date marks ("Opened: September 14, 2026", "Proposed: Fall 2026"). Each row is labeled with the business's name in bold and its town in parentheses. Vague dates (a season, a month, a year, "by the end of 2026") are bars over every day they could mean; exact days are dots. A date that moved since the previous report keeps a gray dashed outline where it was, with an arrow to where it is now, and its label says so ("moved, was summer 2026"); the newsletter's image leaves the outline off when the old date is outside its window. It opens on a window, 90 days back to a year ahead (`[charts] calendar_days_back` and `calendar_days_ahead`). Each group has its own date axis; items that have passed are filled in a faded tint of their color, as calendars dim past events, and items still ahead in full color. Entries dated before the window are left out, so no row opens empty. On the website it fills the window and is interactive: drag the dates forward or scroll to zoom to later dates, and each name, bar, dot, and date label links to its business page (hover for the full sentence). A future date on a business whose stage already happened ("opened", but "spring 2027") reads "Expected". The newsletter's image shows every entry in the window, and items later than the window are listed as text under it.
3. **Coming up** (newsletter only, right under the calendar): at most five dates in the next six months. The full report has the calendar, which shows them all.
4. **By the numbers:** "The biggest moves, by jobs added or cut" (full report only; the draft issue offers it ready to paste in).
5. **Hiring now:** businesses the report says are hiring, recruiting, or holding a job fair within the last 90 days, pay first.
6. **Job fairs and other events:** upcoming job fairs, public hearings, and similar events (the sentences with a word from `[events] keywords` in `config/events.toml`), date first, with a link to the state's Central New York career fair directory.
7. **Jobs announced, hiring later:** businesses that announced new jobs but may not be taking applications yet, with construction-only jobs marked as temporary.
8. **Openings and expansions:** "Open now" (opened, expanding, or finished) and "Opening soon".
9. **Layoffs and closings:** "Layoffs" and "Closings", with workers affected, WARN notice, reason, and date, and where laid-off workers can get help.
10. **Projects and construction:** "Approved or under construction" and "Proposed or planned", with the project's cost and its next step, such as a planning board review.
11. **Other news:** current entries that fit none of the sections above, shown only when there are some. Old news the report still carries (see "Honest scales" under Charts) is left to the searchable table.
12. **Off the list:** the businesses that left the report, split into "never confirmed", last listed as not yet done, and the rest, each kind cut at `max_dropped` with a link to the full report.
13. A footer: a note on who makes the newsletter, **How this works** (where the list comes from, what New, Updated, Off the list, and Unchanged mean, and what a WARN notice is), and links to the searchable table, the full report, and DOL's PDF, with a reader survey link when `[survey] url` is set.

Each section from Hiring now to Off the list opens with one italic sentence on what it holds and who it helps, typed into `templates/newsletter/layout.md`. The two charts sit under short headings, "Timeline" and "By the numbers", set with `heading=` in the layout, because each image carries its full title, which it keeps when shared on its own. Each subsection starts with its own emoji, as the statuses do: ✅ Open now, 🔜 Opening soon, 📉 Layoffs, 🚪 Closings, 🏗️ Approved or under construction, 📝 Proposed or planned, ❓ Never confirmed, and 🗄️ Happened, or old news. The emoji is part of the title, in `[[audience.group]] title` in `config/newsletter.toml` or in `templates/newsletter/sentences.md`.

**How an update is found.** The report often rewords a paragraph without changing any fact. An item counts as updated only when its stage, promised date, new jobs, workers affected, pay, largest dollar figure, WARN notice, or report section changed (`cbw/changes.py`, stored as `Comparison.updated` and `reworded` in `cbw/compare.py`). Every count of updated businesses, in the newsletter, the full report, the charts, the table, and the RSS feed, comes from that one list, so they never disagree. The line then names the change, for example "Expected date moved from ~~November 2024~~ to **January 9, 2025**". **Promised dates.** A paragraph often gives several dates ("construction should begin in March 2025 and be completed by November 2026"). The date shown is the next one still ahead of the report; if all have passed, the last one. A date counts as moved only when the old paragraph did not already promise it, and the old date shown is the one from the same sentence in the old paragraph ("Initial production will start in 2027" to "in 2030"). **Dollar figures.** A figure keeps the words the sentence's grammar ties to it ("$15,000 contract", "$820,000 in tax breaks", "an additional $10 an hour for working on Sundays"), so a grant or contract is not read as a project's cost. **Grounded or flagged.** Every figure and date shown is the report's own words; a test checks this on every archived report. When a paragraph gives several dates or dollar figures, the draft issue's notes list which one was shown, for you to confirm. The words "from" and "to" stay, so the line still reads right if the strikethrough is lost when pasted or read aloud. `redline = false` in `[changes]` turns the strikethrough off. Wording-only edits are counted and left to the full report, which quotes every paragraph with the changed words marked.

**Changes first.** In each subsection, new and updated businesses get a full line each, grouped under "🆕 New" and "🔄 Updated". Businesses with no change share one "🟰 Unchanged" line of names and towns. One unchanged for more than a year (`[promises] stale_days`, 365) says since when: "Interstate 81 (Syracuse, ⚠ unchanged since December 19, 2024)". That is the report where a fact last changed, or that first listed it, by the same test as "Updated" (`Track.unchanged_since` in `cbw/knowledge.py`). Shorter stretches with no change are normal and get no date. They are ordered most recently changed first, so the cap cuts the stalest first; DOL sometimes reprints an entry word for word for years. Limits are set per status, not per section: `max_new` (10), `max_updated` (5), and `max_listed` (8) in `[newsletter]`, which a section or subsection can override. A business that just opened or finished moves to "Open now" under Openings and expansions, as an update ("Now open"). `style` in `[status_marks]` shows the statuses as bold labels (`"labels"`, the default) or as parent bullets with the businesses nested under them (`"bullets"`). A first report, with nothing to compare, lists every business in full.

**Links.** Every business name in the newsletter links to its business page on the site, including businesses that left the report. Links to a web page work in any email client, unlike jump links within an email.

**Status marks.** Each status has an emoji (`[status_marks]`) and always its name too, so nobody has to know the emoji to read it. Set a mark to `""` to show only the name. Screen readers read both, for example "new button New".

**Gaps in the archive.** When the previous archived report is more than 45 days older (`gap_days`), the counts say reports in between are missing, since the changes then add up several reports.

AI paragraphs are off (`[llm] enabled = false`, and `words = 0` in each section). `templates/newsletter/layout.md` places each part with a line such as `{{ part("brief") }}`: move the line to move the part, or delete it to leave the part out.

## Who the newsletter is for

One newsletter, with a section for each group of readers. Each section's filters, fields, and subsections (`[[audience.group]]`) are set in an `[[audience]]` block in `config/newsletter.toml`; `templates/newsletter/layout.md` sets their order and the sentence under each heading. A business is listed once, in the first part it fits (`repeat_businesses` changes this):

| Section | Most useful for | What it lists |
|---|---|---|
| Hiring now | People looking for work | Businesses hiring now: pay, jobs, roles named, when |
| Jobs announced, hiring later | People planning their next job | New jobs announced, largest first: pay, jobs, when |
| Openings and expansions | Shoppers and people who sell to local businesses | "Open now" and "Opening soon": jobs, money, when |
| Layoffs and closings | People who work there, and employers hiring | "Layoffs" and "Closings": workers affected, WARN notice, the reason given, when |
| Projects and construction | Construction workers and neighbors | Projects by stage, largest investment first: cost, jobs, when, next step |

Within a subsection, new businesses come first, then updated, then unchanged; dated subsections go by date. Within each status the biggest changes come first: an updated business counts its size, on a tenfold scale, times how much of it the change touches, with the weights in `[ranking]` in `config/newsletter.toml`. Ties go to the larger jobs figure, then dollars.

## Setup (one time, about 15 minutes)

1. **Settings > Actions > General > Workflow permissions:** choose **Read and write permissions**.
2. **Settings > Pages:** under "Build and deployment", set Source to **GitHub Actions**. Then **Actions > Publish site > Run workflow** once. The site appears at `https://<owner>.github.io/<repo>/` within a few minutes. (Not "Deploy from a branch": GitHub does not rebuild that kind of site when a workflow commits, so it would miss new reports. `.github/workflows/pages.yml` publishes after every watch and rebuild run instead.)
3. **AI summaries (optional, free; off by default, turn on with `[llm] enabled = true` and `words` above 0):**
   1. Make an account at [openrouter.ai](https://openrouter.ai) and create an API key. No payment is needed for free models.
   2. In this repo, go to **Settings > Secrets and variables > Actions > New repository secret**. Name it `OPENROUTER_API_KEY` and paste the key.
4. **Actions > Watch DOL report > Run workflow** to test the download from GitHub.
5. To get emails, **Watch** the repo (Custom > Issues).

## Each new report (about 5 minutes)

1. You get an email for a **"Newsletter draft: <date>"** issue.
2. Open the issue on GitHub, select the draft from its title down to the line before "Notes", and copy it.
3. In Substack, start a new post and paste. Copying the rendered issue (not the raw Markdown) should keep headings, bold text, lists, and links. Check this on your first report.
4. Read it over, then publish or schedule it.
5. Close the issue.

Substack has no official way to post through code, so this last step stays manual. Unofficial tools that log in with your browser cookies exist, but they break often and risk your account.

## What needs you, and when

The workflow only opens an issue when something needs a person:

| Issue | What to do |
|---|---|
| Newsletter draft | Paste it into Substack (above). |
| Download from DOL failed | DOL's site blocked GitHub or was down. Download the PDF in a browser and upload it to `inbox/` (Add file > Upload files). Any file name works. |
| Pipeline needs a look | An upload was not the report, a PDF would not parse, or a report failed the sanity checks. The issue says which. Later problems are added as comments while it is open. If DOL changed the layout, see [CONTRIBUTING.md](CONTRIBUTING.md). |
| No new DOL report in 45 days | GitHub turns off scheduled workflows after 60 days without a commit. Check DOL's page; upload a PDF to `inbox/` if there is a new one. |

Each report also lists **Unclassified numbers**: figures the parser could not label. If one should have been a jobs figure, add its noun or verb to `config/facts.toml`. No code changes are needed.

## Charts

Every chart is made for every report and shown on the site. `templates/newsletter/layout.md` places them with `{{ part("calendar") }}` and `{{ part("businesses") }}`; the newsletter has just the calendar, and the draft issue lists the rest under "More charts you can add", each with its image, alt text, and its numbers in words, ready to paste in.

| Name | Shows | Mainly for |
|---|---|---|
| `calendar` | Every dated entry on one timeline: job fairs, hiring, layoffs, and projects | Everyone |
| `businesses` | Businesses adding and cutting the most jobs | Job seekers, recruiters |

Ten other charts were removed in December 2026 to keep the product small. Ideas for new charts are tracked as GitHub issues labeled `idea`.

**Honest scales.** The report rarely names job types and often gives no jobs figure, so jobs charts say "as stated". Projects above `megaproject_jobs` (Micron's 9,000) are left out of jobs bars and named in the subtitle, and entries whose latest year is older than `recent_years` (old news DOL still carries) do not count toward jobs. An entry that mentions no year is dated by the report it has been unchanged since, so one DOL reprints word for word for years counts as old news too: in the December 14, 2026 report, 15 entries unchanged since December 19, 2024, such as Ispice and Hannaford. The same rule keeps old news out of sections with `recent_only`.

**Accessibility.** Charts are made with [Altair](https://altair-viz.github.io/) (Vega-Lite) and saved in `site/charts/<report>/` as a PNG, an interactive page, and JSON:

- Adding and cutting jobs sit in separate panels with text labels, so color is never the only cue.
- Every bar and point is labeled. The blue and orange pair was checked for colorblind readers, and both have at least 3:1 contrast against white ([WCAG 1.4.11](https://www.w3.org/WAI/WCAG21/Understanding/non-text-contrast.html)).
- Large text on a solid white background, readable on a phone and in dark-mode email.
- Each mark has its own screen-reader label, and every chart's numbers are written out as text. On the site they sit under each chart, collapsed behind "Show this chart as a list", with each business's name linked to its page.

Substack may not carry images over when you paste. If a chart is missing, drag its PNG from `site/charts/<report>/` into the post, and set its alt text to the line given.

**Drill-down.** On the site, every bar and point is a link to the business's profile, or to the table searched for its name when it has none. The list under each chart ("Show this chart as a list") links each business's name the same way, for keyboard and screen-reader users (chart marks themselves cannot take keyboard focus), so one list is both the chart's long text version and its links (`linked_lines` in `cbw/charts.py`). On the page, the chart's title and subtitle wrap to the window, and its frame grows or shrinks to fit the chart once it is drawn. The chart library is saved once in `site/charts/vendor/` and served from the site, so charts load no code from outside servers.

**Saving a chart.** Each chart's menu (vega-embed's `actions`, export only) saves it as PNG or SVG. In the browser, a line under the subtitle names the report the data comes from and the day the chart was viewed, and the file name ends with that day, so a saved copy says when it was made. The PNG the build writes for the newsletter leaves that line out, so rebuilding does not change it.

**The calendar** shows each business on one row. When an entry promises several dates, each gets a mark on that row, and the mark's tooltip quotes the sentence that says what it is for (Micron: June 2027, 2030, 2033, and 2041). Marks too close for a label each share one: "Layoffs: Mar 31, 2027 and Apr 14, 2027". A business listed for a job fair also gets a row of its own for its promises. The calendar marks a date that moved since the previous report with a gray dashed outline at the old date and an arrow to the new one, and says "moved, was summer 2026". It shows a dashed line for today. On the site that is the reader's own date; in a newsletter image it is the report's date.

**Home page.** `site/index.md` (`templates/home.md`, filled in by `write_home` in `cbw/site.py` with numbers from `home_info` in `pipeline.py`) is written in the maintainer's voice. It opens with what the site is (the headline and the line under it) and a short intro: what the Department of Labor's report is, what makes it hard to follow, and what this site does about it, with the number of businesses tracked and in the latest report, then a link to the latest report. "Find what you need" gives one line of links per task: looking for work, researching a business, tracking layoffs and closings, following the local economy, reading past reports, and using the data. Then how to get each new report (`subscribe_url`), "How it's made" (the source, the accuracy check, and how AI was and wasn't used), the maintainer's signed note ("Why I built this"), "Acknowledgements" (the state office that prepares the report).

**All reports.** `site/reports/index.html` (`templates/table/reports.html`, filled in by `write_reports_table` in `cbw/table.py`) is a sortable table of every report, newest first, with a year filter and a date range, with what changed in each since the one before: businesses listed, new, updated, and off the list (from `Comparison`), new jobs announced and workers affected by new layoffs (`new_jobs` in `cbw/charts.py`, which adds up only the new businesses by the jobs chart's rules), and links to the report's searchable table and the state's PDF. "All reports" on each report page and the About page link here.

**About page.** `site/about.md` (`templates/about.md`, filled in by `about_markdown` in `cbw/site.py`) explains where the information comes from, how a report becomes the site's pages, how it's checked, how AI was used, and how to report a mistake. The thresholds it quotes come from `cbw/checks.py`, so the page can't drift from the checks.

**Searchable table.** Each report gets `site/tables/<report>.html`: every entry, searchable and filterable by type, industry, county, town, stage, reason given, "since the report of" the previous report's date, and "pay stated", and sortable by business, type, stage, industry, jobs, or date. Filters and sort order are kept in the link (for example `?category=Manufacturing&kind=Opening&sort=jobs-desc`), so a filtered view can be shared or bookmarked. A filter in the link can name several values joined by `|` (`?stage=Proposed|Planned`), which matches any of them. Business names link to their profiles. It works with a keyboard and screen reader and needs no outside scripts. The newsletter footer links to it. Both tables say that the industry is our best guess from the report's wording, since DOL gives none.

**Business profiles.** `site/businesses/<business>.html` (`templates/business/page.md`, filled in by `business_profile` in `cbw/knowledge.py`) opens with links to every profile and to the page as plain text, then, top to bottom:

- **Description**, when the maintainer has written one in `config/business_metadata.toml`, with a link to its source. DOL's report says what a business is doing, not what it is, so most pages have none.
- **Key facts**: status (the stage, with the next date while it is still ahead, or that the business is off the list), industry, town and county, address, which reports list it, the report it has been unchanged since (while still listed), and whether a WARN notice was filed.
- **Latest entry**: DOL's paragraph word for word, with an italic line saying which report it is from. What changed is in the history.
- **Timeline**: a chart of each report where a fact changed (`deltas` in `cbw/changes.py`, so wording-only edits are left out), drawn by the report calendar's own code (`business_rows` and `business_chart` in `cbw/newsletter/timeline.py`). Every change sits on one timeline, with no section title over it, since each bar's label already names the stage. Dates the report gives are dots and bars; a change with no date of its own is a ring on its report's date. When a promised date moved, every earlier date stays as a gray dashed outline, with arrows to the next, so a date that slipped twice shows the whole chain. The chart can be dragged and zoomed. Under it, "Show the numbers in this chart" lists the same changes by year, newest first, date first ("December 18, 2026: Proposed, $85 million, hundreds of construction jobs. Earlier dates: summer 2026 (report of January 22, 2025); fall 2026 (report of November 23, 2026).").
- **History**: every report that lists the business, newest first. The first shows the full paragraph. Each later one gives what changed in one sentence ("Expected date moved from ~~fall 2026~~ to **December 18, 2026**."), then the paragraph word by word, removed words struck through and added words in bold; or "No change.", so readers can see how long nothing changed.

`site/businesses/` lists every business as a table built like the report table, one row per business with its latest entry: the same filters (including industry, county, and town) plus "Latest report" (still listed or off the list), and two more sortable columns, First listed and Last listed. It leaves out what is happening, jobs, pay, and date, which are news from one report; each profile and report has them. Search still finds words from the entry. The plain list, `site/businesses/index.md`, stays on GitHub for `llms.txt` and is left out of the site. The report date in each italic line, and each history heading, links to the business's own line in that report.

**Report pages.** Each report's page is the newsletter in full, built by the same code (`render_report` in `cbw/newsletter/render.py` with `full_report_settings`), so the two cannot disagree. The differences: every current entry is listed (no "And N more"; old news stays in the searchable table), each quote is the whole paragraph with words changed since the last report marked, unchanged businesses fold to one line that opens to the paragraph, and the page adds links to the previous and next reports, an "On this page" list, links under each section heading to the table filtered for that section ("Search and sort these in a table:", set by `table_views` in `config/newsletter.toml`), every chart, and a link to maintainers' notes (`site/maintainers/<report>.md`: numbers the parser could not label, and parser warnings). Each entry's line has an anchor (`#entry-<business_id>`, the same in every report) that business pages link to, and headings that start with an emoji get ids without a leading "-" (`#open-now`). On report and business pages, a script in the page layout (`templates/jekyll/default.html`) adds a link icon ("Copy link to section" or "Copy link to entry") to each heading and each business's line, opens a fold when a link points into it, and highlights the place linked to. AI paragraphs are never used in the full report.

## Customizing

Everything below is plain text. Edit it on GitHub and the next run uses it.

| File | Controls |
|---|---|
| `config/newsletter.toml` | Name, survey link, counties, items per section, section titles, subsections, which charts appear and in what order, what each line shows, strikethrough for changes, AI settings, tone, banned phrases, allowed names |
| `config/prompts/*.md` | What the AI is asked to write. `system.md` holds the rules for every paragraph. |
| `templates/` | The wording and layout of the website and the newsletter: the home and About pages, business pages, the searchable tables, chart pages, the feed, `llms.txt`, the site footer, and the newsletter: its intro, the note on who makes it, the notes under each section's heading, the order of its sections (`newsletter/layout.md`), and its fixed sentences. [templates/README.md](templates/README.md) says which file is which page. |
| `config/facts.toml` | Which nouns and verbs make a number a jobs figure, money, pay, square feet, and so on |
| `config/categories.toml` | Industry categories and their keywords |
| `config/events.toml` | Stages (proposed, opened, closing, and so on), the words that start a stated reason, reason themes, and the words that mark a sentence as a job fair or other event (`[events] keywords`) |
| `config/places.toml` | Words that mean a name is a building or office, not a town; the region's towns and their counties; named sites and their towns |
| `config/names.toml` | Business name corrections, such as "LOCKHEED MARTIN'S" to "LOCKHEED MARTIN". Names not listed are used as printed. |

To make a section for a new audience, copy an `[[audience]]` block in `config/newsletter.toml` and change its id, title, focus, and filters. Then place it with a line such as `{{ part("retail") }}` in `templates/newsletter/layout.md`.

### About the AI step

- **Models.** Each run asks OpenRouter's public model list which models are free right now. Models in `preferred_models` go first; any other free model is the fallback, so a retired model never breaks the run.
- **Limits.** Free OpenRouter accounts get 50 requests a day, and failed requests count. A newsletter uses about 7 to 20. `max_requests` caps it.
- **Checks.** A paragraph is rejected and the next model tried if it uses a number or a capitalized name that is not in the data it was given, a banned phrase, Markdown, or too many words. Regional names such as "Syracuse" are always allowed (`allowed_names`). The issue's Notes list which model wrote each paragraph, what was rejected, and why.
- **Privacy.** Only facts already in DOL's public report are sent. Some free model providers may keep prompts.

## Data for people and AI tools

- `data/reports/<date>.json`: every entry with all extracted fields. See [site/DATA.md](site/DATA.md).
- `site/data/entries.csv`: one row per business ever listed, with its first and last report. Rows are grouped the same way as the business profiles (`track_businesses`), so the same name in a different town is a separate row, and the CSV, the profiles, and the home page count the same businesses.
- `site/businesses/<business>.md`: one profile per business with its history across reports (a page on the site, plain Markdown on GitHub).
- `data/graph.json`: businesses, towns, counties, categories, unions, and reports as nodes and edges. NetworkX, Gephi, and Cytoscape can read this node-link layout.
- `site/llms.txt`: an index of these files for AI tools ([llms.txt convention](https://llmstxt.org)).

## Running locally

Needs Python 3.12 or later. CI and the workflows run 3.12.

```bash
pip install -r requirements.txt
```

```bash
python pipeline.py build
```

```bash
python pipeline.py newsletter
```

```bash
python pipeline.py images   # business timeline PNGs; the publish workflow runs this, and they are never committed
```

```bash
python -m pytest -q
```

```bash
ruff check . && ruff format --check .
```

`build` rebuilds everything from `archive/`. `newsletter` writes `newsletter/<latest>.md`, with AI paragraphs only if `OPENROUTER_API_KEY` is set. Tests include unit, regression, golden-file, and doctests. `pip install -r requirements.txt` also installs spaCy's English model.

If a change to the report is intended, refresh the golden file and review the diff before committing:

```bash
UPDATE_GOLDEN=1 python -m pytest -q tests/test_compare_and_report.py
```

## Code layout

Each module does one job, in pipeline order. [ARCHITECTURE.md](ARCHITECTURE.md) lists them all, with a component diagram, the files each one opens, and the data types they pass along. A test fails if that list and the code disagree. Shared types live in `cbw/models.py`. Docstrings follow the Google style, and `ruff` enforces them.

## Limitations

- The parser reads a two-column Word layout by word position. DOL edits the document by hand, so layout changes can break it. The sanity checks hold back a report that parses badly, and the tests pin the November 2026 report's counts.
- Figures are what the report states, found by pattern matching and grammar parsing. They are not official employment statistics.
- "Possibly stale wording" is a hint list, not a verdict.
- The archive starts with the December 2024 report and has gaps where a report could not be found. "First listed" means first listed in this archive.

## Licenses

- **Code:** GNU AGPL-3.0 (see `LICENSE`). If you run a modified version as a public service, you must share your changes.
- **Reports, data, profiles, and newsletter drafts** in `data/`, `site/`, and `newsletter/`: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit "CNY Business Watch" and NYS DOL.
- **The PDFs in `archive/`** are NYS Department of Labor's publications, kept here for reference. They are not covered by the licenses above.
