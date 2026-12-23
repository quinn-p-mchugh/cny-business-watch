# Changelog

## 0.6.0 (unreleased)

### Added

- Links to one place on a report or business page. Every section heading and every business's line on a report page, and every heading on a business page, gets a small link icon that copies that place's address. Its tip says "Copy link to section" or "Copy link to entry", then "Link copied". To keep pages uncluttered, it shows only when the pointer is over the line, when it has keyboard focus, or after a tap on the line on a touch screen. A link to a folded line opens the fold, and the place linked to is highlighted. The script is written into the page layout (`templates/jekyll/default.html`), not loaded from another server. Businesses "Off the list" get anchors too.

- A `business_id` on each entry in `data/reports/*.json`, and as the first column of `site/data/entries.csv`: the business's id across every report, the same as its page's address (`trader-joe` for `site/businesses/trader-joe.html`). Following a business from report to report used to mean matching names and texts again; now it is one lookup. Keys alone can't do it: Starbucks entries take " #2" and " #3" in different orders from report to report.

- Every promised date on the calendar, not just one per business. Each other promise is a mark on the business's row, labeled "Expected" for openings and projects, and its tooltip quotes DOL's sentence. Micron now shows June 2027, 2030, 2033, and 2041, and Novanta both layoff dates, March 31 and April 14, 2027. A business listed for a job fair also gets its own row for its promises (`with_promises` in `cbw/newsletter/timeline.py`).

- A `dates` list on each entry in `data/reports/*.json`: every date the entry gives, each with the date as printed, the first and last day of its period, its sentence, and whether it is a promise. Only two were kept before, so Micron's entry kept "in 2030" and "January 16, 2026" and dropped nine others, such as "in 2033" and "in 2041" (`date_mentions` in `cbw/dates.py`). Pages and the newsletter are unchanged.
- A table of all reports (`site/reports/index.html`, at `/reports/`), one row per report, newest first, sortable by any number and filterable by year or by a range of dates. It's built like the other searchable tables. Each row gives the businesses listed, how many are new, updated, and off the list since the report before, the new jobs announced and workers affected by new layoffs (added up from the new businesses only, by the jobs chart's rules, so a business the state keeps listing isn't counted again), and links to the report, its searchable table, and the state's PDF. It replaces the "Every report" list at the bottom of the home page, so it can grow without making the home page longer.
- Entries DOL reprints word for word for years now count as old news. An entry that mentions no year is dated by the report it has been unchanged since, not treated as current. In the December 14, 2026 report, 15 entries unchanged since December 19, 2024 become old news. 8 of them (such as Ispice, Hannaford, and Lotte Global) leave "Hiring now" and "Projects and construction" and move to the full report's "Everything else in this report", and the 5 with jobs figures leave the jobs chart (`is_recent` in `cbw/charts.py`).
- "Unchanged since" dates. DOL sometimes reprints an entry word for word for years: American Freight's two closings have read the same since December 19, 2024. Each unchanged business now says the report where a fact last changed, or that first listed it: "(Clay, since December 19, 2024)" in the newsletter's "🟰 Unchanged" line, "*(Unchanged since the report of December 19, 2024)*" on its own line under the business in the full report and "In 60 seconds", and an "Unchanged since" key fact on its page. Unchanged businesses are ordered most recently changed first, so the `max_listed` cap cuts the stalest first (`Track.unchanged_since` in `cbw/knowledge.py`).
- An About page (`docs/about.md`): where the information comes from, how a report becomes the site's pages, how it's checked, how AI was used, and how to report a mistake.

- A timeline on every business page, drawn by the report calendar's code: each report where a fact changed, with dots and bars for the dates the report gives and a ring on the report's date when it gives none. A promised date that moved more than once shows the whole chain of earlier dates as gray dashed outlines with arrows (the Aquarium's opening: summer 2026, then fall 2026, then December 18, 2026). It can be dragged and zoomed, and its list, by year and newest first, is folded under "Show the numbers in this chart" (`business_rows` and `business_chart` in `cbw/newsletter/timeline.py`).
- `python pipeline.py images` draws each business timeline's PNG from the spec `build` saves beside its page. The publish workflow runs it before deploying, and the images are git-ignored: 183 images of about 200 KB each change with every report, which would add about 36 MB to the repository each time.
- An optional description at the top of a business page, written by the maintainer in `config/business_metadata.toml`, with a link to its source.
- A menu on every chart for saving it as PNG or SVG. A line under the subtitle names the report the data comes from and the day the chart was viewed, and the file name ends with that day, so a saved copy says when it was made.
- Grounded or flagged: every figure and date the newsletter shows must appear word for word in the report's paragraph. A test checks this on every archived edition (`ungrounded` in `cew/checks.py`). When a paragraph gives several promised dates or dollar figures, the draft issue's notes say which one was shown ("Check Fairfield Inn & Suites: dollar figure shown is '$24.1 million project', the largest of 2."), so a person confirms it instead of the parser guessing silently. November 2026 has 11 such notes.
- Moved dates on the calendar and the timelines: a gray dashed outline where the date was in the previous report, an arrow to where it is now, and a label such as "moved, was summer 2026". It uses the same test as the newsletter's "Expected date moved" line (`cew.changes.date_moved`).
- A calendar near the top of the newsletter and full report ("What happens when"): every dated entry on one timeline, grouped by type, placed by the same functions as the sections. Entries no section shows are grouped by stage (`[charts.calendar_groups]`), and each row says what its date marks ("Opened: September 14, 2026"). Vague dates and deadlines are bars, exact days dots. It opens on a configurable window (`calendar_days_back`, `calendar_days_ahead`); on the website it fills the window and can be dragged and zoomed to any date, with names, bars, dots, and date labels linked to company pages. Each group has its own date axis; past items are filled in a faded tint (outline in full color), future ones in full color. The newsletter's image shows the window, with later items listed as text underneath.
- The newsletter is built around what changed since the last report. Each business is one line: name and town first, "(new)" or "(updated)", what changed, then pay, jobs, workers, or dollars, DOL's first sentence, and a date or next step.
- Field-level change detection (`cew/newsletter/changes.py`). An item counts as updated only when its stage, promised date, jobs, workers affected, pay, dollar figure, WARN notice, or section changed, and the line names the change with the old value struck through ("Expected date moved from ~~November 2024~~ to **January 9, 2025**"). Wording-only edits are counted, not listed. `[changes] redline` turns the strikethrough off.
- "How this works" under the title (`[about]`): where the list comes from and what New, Updated, and Off the list mean.
- Status marks: "🆕 New", "🔄 Updated", and "➖ Off the list", always with the words (`[status_marks]`).
- Each subsection lists new and updated businesses under "🆕 New" and "🔄 Updated", and folds unchanged ones into one "Still listed, no change" line of names. `[status_marks] style` picks bold labels or parent bullets.
- "In 60 seconds" at the top, its bullets grouped under "🆕 New" and "🔄 Updated" like the sections, each with its figures and a sentence on what it is, and "Also changed since ..." near the end: updates no section showed, and businesses that left the report, split into "never confirmed" and the rest, with a link when a new entry names a dropped business (a plant's new owner, for example). Gaps in the archive are called out.
- "Hiring now" (hiring, recruiting, or a job fair within 90 days) before "Jobs announced, hiring later". Construction-only jobs are marked as temporary.
- Projects split into "Approved or under construction" and "Proposed or planned", with the next step (a planning board review, a hearing) when the report gives one.
- Where laid-off workers can get help, under the Layoffs heading: Rapid Response, Central New York career centers, and the WARN dashboard.
- Every business name in the newsletter and full report links to its company page, including in "Coming up" and the dropped list. Towns follow names in parentheses, bold with the name, and DOL's sentence is quoted under each line.
- A business that opened, closed, or finished says how it got there: "Went from planned to open on June 22, 2026", with the date when the report gives one. Company pages label changes "In short" and "Exact wording", and name the report where the business had its previous entry.
- Business pages, top to bottom: links to every profile and to the page as plain text, the description, key facts (status, industry, town and county, address, which reports list it, WARN notice), the latest entry word for word, the timeline, then the history. The history runs newest first and starts with the latest report; each report gives what changed in one sentence, then the paragraph word by word, or "No change.". "Figures in the latest entry", "What changed", and the link to the latest report's table are gone: the figures were often mislabeled, the word-by-word changes are in the history, and "All business profiles" leads to the same businesses. Each heading in the history and the latest entry links to the business's own line in that report.
- A short note on who makes the newsletter and how to work with them (`[pitch]`): a line under the title, a paragraph at the end, and a footer on every website page.
- Every entry's line in the full report has an `#entry-<key>` anchor that company pages link to.
- `[survey]`: a reader survey link under the title and at the end.
- Limits per status: `max_new`, `max_updated`, and `max_listed`, for the newsletter, a section, or a subsection, replacing `max_items`. Updates are no longer cut to make room for new items.
- A business that just opened or finished stays in its section as an update, placed by its previous stage.
- `[[audience.group]]` subsections (by phrases, stages, figures, or date, with an age limit), `note`, `brief_label`, and `audience:<id>` in `[layout] order` to place one section.
- A "Job fairs and other events" block near the top of the newsletter: job fairs, public hearings, and similar events, date first, upcoming before recently held. Keywords, the look-back window (60 days) and the note are set in `[events]` in `newsletter.toml`.
- `past_days` for newsletter sections. The Layoffs section is split into "Upcoming" and "Past", and leaves out layoffs dated more than 90 days before the report.

- ARCHITECTURE.md is now checked against the code. A test fails when a module is missing from "Every module", or when "Files each module opens" disagrees with what `build` and `newsletter` actually open. It records every file opened during the existing end-to-end test run with Python's built-in audit hooks (`tests/test_pipeline.py`), so it adds no dependency and no extra run.

### Changed

- A business's line on a report page is anchored by its business id (`#entry-<business_id>`, the same as its page's address), not by its entry key, so the anchor is the same in every report that lists it. Headings that start with an emoji get ids without a leading "-": `#open-now`, not `#-open-now`, and `#off-the-list`, not `#-off-the-list`. Links shared with the old ids for those headings now go to the top of the page.

- Faster `build` and tests. A local run of the test suite takes about 90 seconds instead of 155. Two changes did it, and every page and data file comes out byte for byte the same. First, the 183 business timeline charts skip Altair's Vega-Lite schema check, which took about 40% of a build; the same code draws every timeline, so `tests/test_knowledge.py` checks two of them instead (`write_timelines` in `cbw/knowledge.py`). Second, a PDF is read only once per process: `parse_pdf` in `cbw/parse.py` and `text_fingerprint` in `cbw/archive.py` keep their results by the file's bytes, so `build` and `newsletter` run together, and the tests, no longer parse the same report several times.
- A new order for the newsletter and report page, grouped by what a reader is looking for: "In 60 seconds", the calendar, the jobs chart (report page only), then **Hiring now**, **Jobs announced, hiring later**, **Openings and expansions** ("Open now" and "Opening soon"), **Layoffs and closings** ("Layoffs" and "Closings"), **Projects and construction**, **Other news**, and **Off the list**. The newsletter keeps "Coming up" right under the calendar. Each section opens with one italic sentence on what it holds and who it helps, replacing the "Most useful for" lines. Who makes the newsletter and "How this works" (now also explaining 🟰 Unchanged) moved to the end, so the news comes first. A new intro replaces the tagline: what the state's report is, that the page sorts it by kind of news and shows what changed, and a link for new readers to "How this works" (on the report page, from the newsletter too, since jump links don't work in every email). "How this works" no longer opens with the same sentence about the state's report. Before, "Jobs announced, hiring later" was a subsection of "Hiring now", and openings had no section of their own.
- "In 60 seconds" names every new business and the biggest updates, up to `brief_items`, each labeled with the section it is in. Before, it gave one item per section and a "Biggest change", so most new businesses were not named. A first report, with nothing new, still gives the top item of each section.
- Layoffs and closings are split by kind, "Layoffs" and "Closings", instead of "Upcoming" and "Past (last 90 days)". The 90-day cutoff is gone, so a layoff the state still lists stays on the page; old news is still left out by the `recent_only` rule.
- On the report page, unchanged businesses fold to one line, indented and spaced like a bullet, their name and figures, that opens to "*(Unchanged since the report of ...)*" and the state's paragraph, so new and updated businesses stand out. Businesses that left the report fold the same way.
- A business that just opened or finished moves to "Open now" under Openings and expansions, as an update ("Now open"), instead of staying in its old section.
- The report page leaves out old news (entries older than `[charts] recent_years`, the same rule as the charts), instead of listing it under "Everything else in this report". The searchable table and business pages still have every entry. In the November 23, 2026 report, that is 4 entries, such as the Trammell Crow distribution center proposed in 2019.
- A part inside `{% if full %}` or `{% if not full %}` in `templates/newsletter/layout.md` shows only on the report page or only in the newsletter, and the chart gallery and report page follow that (`parts` in `cbw/templates.py`).
- The home page's "Layoffs" link points to the new "Layoffs and closings" heading.
- The charts sit under short headings, "Timeline" and "By the numbers", instead of headings that repeated the title drawn on the chart. Each image keeps its full title, so it still makes sense shared on its own. A part's heading can be set in the layout: `{{ part("calendar", heading="Timeline") }}`.
- Each subsection starts with its own emoji, as the statuses do: ✅ Open now, 🔜 Opening soon, 📉 Layoffs, 🚪 Closings, 🏗️ Approved or under construction, 📝 Proposed or planned, ❓ Never confirmed, and 🗄️ Happened, or old news.
- A promised date that has passed shows on the business's own line ("Was expected September 18, 2026; no update in the report yet."), even when the quote gives the date, instead of in a list of passed dates at the end of the report page. In the November 23, 2026 report, that is the same 18 businesses the list had, less one now left out as old news.
- The newsletter and report page are laid out by one template, `templates/newsletter/layout.md`, with your own words typed right in: the tagline, the note on who makes it, "How this works", the sources note, the survey lines, and the notes under each section's heading. Each part the code builds is one line, such as `{{ part("brief") }}`: move the line to move the part, or delete it to leave the part out. Words wrapped in `{% call part("cutting") %} ... {% endcall %}` show under that part's heading and are left out with it when it's empty. It replaces `newsletter/top.md`, `newsletter/bottom.md`, `[layout] order`, `[about]`, `[pitch]`, `tagline`, `footer`, `subscribe_line`, the survey's `top` and `bottom`, each section's `useful_for` and `note`, and `[events] note`. The "Off the list" note moved to `sentences.md` (`dropped_note`), and the site footer's words from `[pitch] site` into `templates/footer.html`. Section titles stay in `config/newsletter.toml`, because the calendar's rows and the AI prompt use them too. Output is unchanged.
- Less to read around each chart on the site. The two lists under a chart, "Show the numbers in this chart" and "Show the businesses behind each bar or point", gave the same businesses and figures, so they are now one, "Show this chart as a list", with each business's name linked to its page. It is still the chart's long text version and still gives keyboard users the chart's links (`linked_lines` in `cbw/charts.py`). Names cut short on the chart are whole in the list.
- A missing value in `data/reports/*.json` is now always `null`. Text fields such as `town`, `stage`, `expected_date`, and a fact's `qualifier` used to be `""`, while numbers were `null`, so readers had to check two ways. `site/DATA.md` gives each field's type and says which can be `null`, and `tests/test_data_docs.py` fails when it and `cbw/models.py` disagree. Pages and the newsletter are unchanged.
- One word for each thing, everywhere: "business", never "company" or "employer", and "report", never "edition". This covers code names, data fields, files, folders, and web addresses, as well as what readers see. DOL's own words and proper names, such as Oswego Beverage Company, stay as printed. Breaking changes for anyone who used the old addresses or fields:
  - Business pages moved from `companies/` to `businesses/`, and their timelines from `charts/companies/` to `charts/businesses/`.
  - Report pages moved from `editions/` to `reports/`, and the parsed data from `data/editions/` to `data/reports/`.
  - The chart called `employers` is now `businesses`.
  - In the JSON and `entries.csv`, `company` is now `business`, and `edition_id`, `edition_date`, and `edition_month` are now `report_id`, `report_date`, and `report_month`. The `entries.csv` column `editions` is now `reports`. Graph nodes are `business:<slug>` and `report:<id>`. The newsletter setting `repeat_companies` is now `repeat_businesses`.
  - Old addresses are not redirected.
- The website's files moved from `docs/` to `site/`, because `docs/` usually means documentation. Pages publishes `site/` through the workflow, so web addresses don't change.
- `newsletter.toml` and `prompts/` moved into `config/` with the other settings. Prompt paths in `newsletter.toml` are now relative to `config/`.
- `cbw/report.py` (maintainers' notes) is now `cbw/maintainers.py`, so "report" in code always means DOL's report or its page.
- The calendar has one group per kind of news. "Hiring and openings" and "Openings and expansions" are now one group, "Hiring, openings, and expansions", "Earlier layoffs and closings" joins "Layoffs and closings", and "Other projects" joins "Projects". The split only followed which newsletter section a business is in, which the calendar doesn't show, so the two names read like the same thing. Each group is sorted by date. A `[charts.calendar_groups]` group with a section's `calendar_label` joins that section's group (`lane_order` in `cbw/newsletter/timeline.py`), and each group keeps its color from report to report instead of taking the next color in line.

- Lists put the biggest changes first. An updated business is ranked by its size times how much of it the change touches: opening, closing, finishing, a WARN notice, or a date pushed back a year or more counts fully; a shorter date move counts in proportion, and a jobs change by its percentage. Size counts on a tenfold scale, so a giant business can't top the list with a small edit. One rule (`Ranker` in `cbw/newsletter/select.py`) now orders each section, the "In 60 seconds" bullets, "Biggest change", and "Also changed"; before, sections ranked updates by business size and "Biggest change" had its own rule. The weights are in `[ranking]` in `newsletter.toml`. Ties go to the larger jobs figure, then dollars, instead of the report's order. On December 14, 2026, Planet Fitness opening now leads "In 60 seconds" ahead of Trader Joe's date firming up; on November 23, 2026, "Biggest change" is Micron's production start moving from 2027 to 2030.
- Businesses with no change are now called "Unchanged" everywhere: "🟰 Unchanged" in the newsletter and on report pages, where the label was "Still listed, no change" with no emoji, and "Unchanged" in the report tables' "Since the report of" filter, where it was "Listed". New and updated businesses are listed too, so "Listed" did not say what set the group apart. The emoji goes only on the newsletter and report labels, next to 🆕 New, 🔄 Updated, and ➖ Off the list. The all-businesses table keeps "Still listed", since there it means a business is in the latest report, changed or not.
- Business pages no longer end with a "Source:" line naming the Department of Labor's report. The line has been there since the first profiles. Since then, the latest entry has come to say which report it is from, with a link, and each report in the history links to its report, so the line repeated them.
- Business pages name the report's section in quotes, in DOL's own heading words: 'Listed under "Layoffs, Closings".' instead of "Listed under layoffs and closings." A business that moves between sections reads 'Moved to "Layoffs, Closings".', and the newsletter's change line quotes both headings.
- A business's timeline puts every change on one timeline, with no section title such as "Openings and expansions" over it. Each bar's label already names the stage, and the title only took up room. A business listed in both sections would now share one timeline too. The report calendar keeps its section titles, since there they group many businesses.
- The website's wording and layout moved out of the Python code into Jinja templates in `templates/`: the home and About pages, each report page's frame, business pages, the plain list of business pages, the searchable tables, chart pages, chart frames, the feed, the footer, the page layout, and `llms.txt`. A new `cbw/templates.py` fills them in. Python still works out every number, date, link, and sentence built from the report's facts. The pages say the same thing as before; `templates/README.md` says which file is which page. `jinja2`, already installed for Altair, is now a direct dependency.
- The newsletter's fixed wording moved into templates too, in `templates/newsletter/`: the top and the end of the newsletter and of each report page, chart images, and the sentences and headings the sections reuse ("In 60 seconds", "Coming up", the counts, the dropped list). `cbw/newsletter/` fills in the values. The newsletter and the report pages say the same thing as before.
- "All reports" on a report page, and the About page's link to every saved PDF, now go to the page of all reports (`reports/`), not the top of the home page.
- The calendar is now called "What's happening when", and its group titles are larger and bold (18px, up from 15px) so they stand out. The chart's title goes from 18px to 20px to stay above them.
- Promised dates say "expected" instead of "due": "Expected: Spring 2027" on the calendar, "Expected in the next 6 months" under Coming up, "Went from opening soon (expected October 2026)", "last listed as planned, expected in 2024", and "was expected September 2025" for dates that passed. The report already said "Expected date moved", so one word now means one thing. It is plainer than "anticipated": plain-language word lists swap "anticipate" for "expect" ([PRISM Readability Toolkit](https://ovpr.uconn.edu/wp-content/uploads/sites/2557/2014/04/PRISMToolkit_WordList_112607.pdf)).
- The home page is rewritten in the maintainer's voice. The headline is now "See which Central New York businesses are hiring, expanding, cutting jobs, or closing.", followed by "Free and independent. No sign-up needed." The intro names what makes the state's report hard to follow and ends with a link to the latest report. "How people use it" is now "Find what you need", one line of links per task. New sections: "How it's made" (the source, the accuracy check, and how AI was and wasn't used) and "Acknowledgements" (the state office that prepares the report, with its address and phone, and a link to its Central New York page). "What's new" and "Where this comes from" are gone: the latest report already says what changed, and "How it's made" covers the source.
- An edition with any figure or date not word for word in its paragraph is now held back from the site and the newsletter, and the workflow opens an issue. Before, this was only a test on archived editions and a note in the draft.
- The home page is rewritten around what readers come to do. It opens with "A free guide to who's hiring, expanding, cutting jobs, or closing in Central New York.", the date of the latest report, and an intro on what the state's report is, why it's hard to use (a PDF, each update replaces the last, nothing marks what changed), and what this site does about it, with how many businesses it tracks. "How people use it" gives one paragraph per task: looking for work, researching a business, tracking layoffs and closings, following the local economy, and using the data, each with its links. Looking for work says how many businesses the latest report lists as planning to hire later, counted by the same code as the report's section (`group_size` in `cbw/newsletter/digest.py`). A signed "Why I built this" note from the maintainer follows, in the first person (AGENTS.md now allows this one exception). The email signup, "What's new", every report, and "Where this comes from" come after. The `home_line` setting is gone.
- The tagline matches the site description: "Who's hiring, expanding, laying off, or closing in Central New York, and what changed since the state's last report."
- "How this works" lists what New, Updated, and Off the list mean, one per line, instead of one long paragraph.
- The note about missing reports reads "We're missing the reports between ... and ..., so these changes may have built up over several reports.", and the home page shows it too (`missing_reports_note` in `cbw/newsletter/digest.py`).
- The report page's extra "Search, filter, and sort every business in this report" link is gone; the footer already links the table. "Notes for maintainers" is now a small "For maintainers: parser checks for this report" line.
- The project is now called **CNY Business Watch**. The repository is `quinn-p-mchugh/cny-business-watch`, the website is https://quinn-p-mchugh.github.io/cny-business-watch/, the Python project is `cny-business-watch`, and the package folder is `cbw/` (was `cew/`). GitHub redirects old repository links, but not the old website address, so links to https://quinn-p-mchugh.github.io/cny-employer-watch/ stop working.
- One name for each thing across the site, newsletter, and feed. A report is named by its date: "Report of November 23, 2026", not "The November 2026 report, updated November 23, 2026", "edition", "issue", or "list". A business is a "business": the tables' "Employer" column is "Business", and "Company profiles" is "Business profiles". The New York State Department of Labor is named in full on the tables instead of "NYS DOL", and "Read DOL's full entry" is "Read the full entry". The table's "Since last edition" filter names the report it compares with ("Since the report of January 22, 2025").
- "How this works" and company pages say what a WARN notice is, from the Department of Labor's own page: the 90 days' notice New York requires before a closing, large layoff, or move at a business with 50 or more full-time employees (`WARN_NOTE` in `cew/prose.py`).
- The homepage links to the newsletter's email signup. The address is `subscribe_url` in `newsletter.toml` (`https://cnybusinesswatch.substack.com`); leave it empty to hide the link.
- The company profiles page (`docs/companies/`) is a searchable, filterable, sortable table instead of a list of names. It has one row per business with its latest entry, the same filters as an edition's table (industry, county, town, and more), a "Latest report" filter (still listed or off the list), and First listed and Last listed columns. What is happening, jobs, pay, and date are left out as news from one report; profiles and report tables keep them, and search still finds words from the entry. The 78 businesses no longer listed could only be found one report at a time before. It reuses the edition table's code (`companies_page` in `cew/table.py`).
- The Place column on the company list and the report tables shows the town alone ("Syracuse", not "Syracuse, Onondaga"), as the newsletter does. An entry that names only a county shows "Onondaga County". The County filter still works. Both use `where` in `cew/prose.py`.
- Both tables say the industry is our best guess from the report's wording, since DOL does not give one.
- The full report's links into the searchable table sit under the section they belong to, after "Search and sort these in a table:", instead of in one "Browse the table" line at the top. Projects and construction gets two: "Approved or under construction" and "Proposed or planned". The links to new and updated businesses are gone. The links are set by `table_views` in `newsletter.toml`.
- A filter in a link to the searchable table can name several values joined by `|`, such as `?stage=Proposed|Planned`, and matches any of them. The list shows a choice for just that link ("Proposed or Planned").
- Shortened quotes and names end with three periods ("...") instead of the single ellipsis character (…). Tests fail if one appears in the report, the newsletter, or a chart page.
- Business names use straight apostrophes ("Trader Joe's"), as DOL's paragraphs do, everywhere they appear: newsletter, report, company pages, charts, and the CSV. The PDF's headings printed them curly (’). Tests fail if a curly apostrophe appears in the report, the newsletter, or a chart page.
- The maintainers' "Numbers not recognized" list uses the report's layout: the business and town in bold, then DOL's sentence quoted under it, with the number in bold.
- The calendar leaves 40 pixels above each group's title, up from 24, so the title sits closer to the group it names (22 pixels below it) than to the one before. The first group's title has the same 40 pixels below the chart's subtitle, up from 13.
- Multi-line chart text (subtitles, the calendar's month-over-year dates) is spaced at 1.5 times its size, as WCAG 1.4.8 recommends. Subtitles were 1.3. The gap between a chart's title and its subtitle matches, up from about half.
- On the website, each chart's numbers are collapsed under "Show the numbers in this chart" instead of always showing as an "In numbers" list. They are still there for anyone who opens them, as the chart's long text alternative.
- Calendar rows read "**Aquarium** (Syracuse)": the name in bold and the town in parentheses beside it, instead of the town after the date on the right.
- Python 3.12 or later is required (`requires-python`, ruff's target), matching what CI tests. It was 3.11, which nothing tested.
- CI checks type hints with `mypy` (`cew/`, `pipeline.py`, `scripts/`). Its 88 first findings were missing annotations and gaps in libraries' type information, not bugs; they were fixed without changing output.
- CI measures test coverage, including branches, and lists what no test runs (86% at the start). There is no minimum.
- Tests now cover downloading the report from DOL (direct PDF, a page linking to it, and both failures), `pipeline.py fetch`, OpenRouter requests and error messages, and job fair lines, with the network replaced by stand-ins. An end-to-end test runs `build` and `newsletter` on a copy of the archive and fails if the result differs from the committed site, data, or newsletter, so output can't drift from the code that makes it.
- CI checks the locked packages for known vulnerabilities with `pip-audit`, on every push and each Monday. The first run found one in pytest 8.3.4 (PYSEC-2026-1845, a shared temporary folder on Unix); pytest is now 9.0.3.
- GitHub Actions are pinned to commit SHAs, with the version in a comment, as GitHub's security guide advises. Dependabot opens a pull request each month when one has a new release.
- Dependencies are listed once, in `pyproject.toml` (dev tools in `[dependency-groups] dev`, which now includes `pydoclint`). `requirements.txt` is a generated lock file that pins every package with hashes. See CONTRIBUTING.md, "Upgrading dependencies".
- Code style is enforced in CI: every function and class has a Google-style docstring with its arguments and return value (`pydoclint`, and `tests/test_docstrings.py` for private and nested ones), and functions stay under 25 statements (`ruff`). Six long functions were split; nine nested helpers and about a hundred docstrings were completed.
- The full report on the website is now the newsletter in full, built by the same code: every entry, whole paragraphs with changed words marked, no limits. It adds previous and next report links, an "On this page" list, shortcuts into the filtered table, and every chart. The old report's parts (added, dropped, and updated lists, county table, glance counts) are replaced by the newsletter's. Maintainers' notes move to `docs/maintainers/<edition>.md`.
- "Updated" means a fact changed, everywhere: newsletter, full report, charts, table filter, and RSS feed all count from `Comparison.updated`. Wording-only changes are `Comparison.reworded`. The November 2026 report now shows 7 updated, not 17.
- Section titles: "Who's hiring" is now "Hiring now", "Who's cutting jobs or closing" is "Layoffs", and "What's being built or proposed" is "Projects and construction".
- Default layout: In 60 seconds, Hiring now, events, Layoffs, Projects, What changed, Coming up. Stories, themes, charts, and "How to read this" are off by default but still available. AI paragraphs are off by default (`words = 0`).
- Events list only upcoming ones by default (`past_days = 0`); a recent job fair puts the employer under "Hiring now". "Coming up" lists at most five dates and leaves passed dates to the website (`max_overdue = 0`).
- `group_by` is replaced by `[[audience.group]]`.
- Only the newest edition gets a newsletter draft. Older editions added later are archived and published on the site without one.
- While a "Pipeline needs a look" issue is open, new problems are added to it as comments instead of opening another issue.
- Company profiles that share a name show the town in their title ("Starbucks, Camillus").
- AI paragraphs are turned off in `newsletter.toml` (`[llm] enabled = false`), so the workflow no longer contacts OpenRouter. No section asked for one (`words = 0`), so the newsletter is unchanged. The code stays; set `enabled = true` and a section's `words` to turn them back on.
- The newsletter is now a plain-language guide: a short version at the top; short stories under plain headlines; the bigger picture; three reader-focused sections (who's hiring, who's cutting jobs or closing, what's being built or proposed), each item written as sentences; what's coming up; and a short "how to read this". About 1,800 words instead of 3,100.
- Company names appear in normal capitalization ("Trader Joe's", "SRC, Inc."), with corrections and known acronyms in `config/names.toml`. Dates are written out ("November 23, 2026").
- Story headlines come from editable phrases per stage in `config/events.toml`.
- AI prompts ask for guidance, not lists, in plain words.

### Removed

- "Also changed since ...", "Biggest change", and "Everything else in this report". Each business now shows in its own section with its change named there, "In 60 seconds" names the new and updated ones, and businesses that left get their own "Off the list" section. `[changes] enabled` and `title` went with them.
- `[charts] include`. The layout places each chart with `{{ part("calendar") }}` and `{{ part("businesses") }}`.
- The pitch line under the newsletter's title. The note on who makes it is at the end.
- The rule that kept a just-opened business in its old section (`as_placed`), since Openings and expansions now lists opened businesses.
- The "Chart image" link under each chart on the site. The chart's menu already saves it as PNG or SVG, and without JavaScript the page shows the image.
- `job_mentions`, `money_mentions`, and `wage_mentions` from each entry in `data/reports/*.json`. They copied the `phrase` of the jobs, money, and pay facts already in `facts`, and nothing read them. They came in with `facts` on December 1, 2026, and one chart read `job_mentions` for a while.
- The first newsletter design's parts: "The short version", the intro, "At a glance", top stories, themes, "How to read this", the all-sections `audiences` part, and the compact "list" line style. The current layout used none of them. Their settings (`[intro]`, `[stories]`, `[themes]`, `[how_to_read]`, `max_figures`, an audience's `style`, each stage's `headline` in `config/events.toml`) and prompts (`intro.md`, `story.md`, `themes.md`) are gone too, about 150 statements in all. Output is unchanged.
- The June, August, and October 2024 editions from `archive/`. They were photocopier scans with no text, so they could not be parsed.
- Ten charts: `sectors`, `changes`, `upcoming`, `layoffs`, `towns`, `projects`, `reasons`, `pipeline`, `counties`, and `trend`, and the `lead` chart setting. They repeated what the newsletter's sections, the calendar, and the table's filters already show, or, like `trend`, measured the length of DOL's list rather than anything a reader could act on. The calendar and `employers` remain. Every chart can be restored from commit `359c6f0`. Ideas for new charts are GitHub issues labeled `idea`.
- Code nothing used. Three counts in `cbw/stats.py` (entries by county, all layoff entries, and entries with an overdue promise) fed the report's tables until December 8, 2026, when the full report moved onto the newsletter's code; the RSS feed's summary still uses the rest. `pipeline_stages` in `cbw/events.py` and the `pipeline` flag on each stage in `config/events.toml` served only the `pipeline` chart removed above. `word_to_int` in `cbw/extract.py` was never called. Output is unchanged.

### Fixed

- Business pages for businesses that share a name link to their own line in each report. The Starbucks page linked to another Starbucks's line in the report of January 22, 2025, and one Chick-fil-A page and the other two Starbucks pages had the same problem, because the anchor came from the entry key, which renumbers from report to report.

- A layoff "between March 31, 2027 and April 14, 2027" is now one span, not two dates. The calendar draws one bar for it, the report and business pages say "Between March 31, 2027 and April 14, 2027", and it counts as passed only after April 14. Novanta and FedEx change. Syracuse Orthopedic Specialists' "between March 9 and 23, 2025" was read as no date at all and now has one (`RANGE_PATTERN` in `cbw/dates.py`).
- When every date an entry promises has passed, the missed one is now the last in its first sentence, which names what the entry is about. Oswego Health Medical Practice "was expected March 2, 2026", the clinic's opening, not summer 2026, when it planned to add specialty hours. No other entry changes (`promised_date` in `cbw/dates.py`).

- `.gitignore` ignored business timeline images under `site/charts/companies/`, the folder before the rename to `site/charts/businesses/`. Running `python pipeline.py images` locally left about 180 PNGs ready to be committed by accident.
- "Search and sort these in a table" showed as a boxed table on report pages when a section had two or more links, because GitHub Pages read the "|" between them as a table. They are now separated by "·", as "On this page" is.
- On report pages, "Happened, or old news" under Off the list sat right under the folded line above it. It now has space above it.
- "On this page" links now make heading ids the way GitHub Pages does, so a heading that starts with an emoji, such as "➖ Off the list", links right (`heading_id` in `cbw/newsletter/render.py`).
- Promised dates the finder missed: "would" now counts as future wording ("The last (fourth) fabrication facility would be completed in 2041"), and so does a date that opens the sentence before "will" ("By June 2027, about 3,000 construction workers will be on site"), but not one followed by "and" ("In 2025, Micron hired Gilbane Co., and they will hire"). Crunch Fitness's September 18, 2026 closing now counts as passed with no news (`is_promise` in `cbw/dates.py`).
- "On this page" on report pages showed as a wide, mostly blank box on phones, because GitHub Pages read its "|" separators as a table. The links are now separated by "·".
- Chart titles and the calendar's key no longer run off the right edge on narrow screens ("Drag or scroll to see l..."); they wrap to the window.
- Business timelines no longer leave a band of empty space under the chart. The frame was sized from a guess; it now fits the chart once it is drawn.
- Business pages no longer give an event's place as the business's address. Micron's page showed Embassy Suites, where Bechtel held a job fair, and I-81's showed the CNY Works Career Center, where its job fair was held. An address in a sentence about a job fair or other event is now left out of the business's addresses. The words that mark an event (`[events] keywords`) moved from `newsletter.toml` to `config/events.toml`, so the parser and the newsletter's "Job fairs and other events" share one list.
- A street name no longer stops at its first street word: Burlington's address was "5671 Circle" and is now "5671 Circle Drive East".
- The labor disputes section's title is now "Labor Disputes/Union Activity", as DOL prints it, without spaces around the slash. A test checks that every section title matches DOL's heading.
- A change line for a business that moved between sections read "Moved in the report moved from ...". It now reads "Moved in the report from ...".
- A chart frame's title on a business page or report page now escapes `&` ("Barnes &amp; Noble" in the HTML), as HTML requires. It was written as it was.
- CI no longer fails on CVE-2026-137940. It is in Pillow's `ImageMath`, which nothing here uses, and has no fixed release yet. The ignore and when to remove it are in CONTRIBUTING.md, "Known vulnerabilities".
- ARCHITECTURE.md had drifted from the code: it left out `cbw/models.py`, the `updated` and `reworded` fields of a comparison, `newsletter.toml` feeding `build`, `table.py` using the newsletter's wording code, and `inbox/` in what a run commits. The Level 3 diagram now also names `changes.py`, `prose.py`, `timeline.py`, and `plain.py`.
- Links on the site, in the feed, and in the newsletter point to https://quinn-p-mchugh.github.io/cny-business-watch/, where the site is. They pointed to `cnybusinesswatch`, which does not exist, so every absolute link returned 404. The same mismatch made the scheduled watch fail, because GitHub Actions builds with the repository's real name.
- The scheduled watch no longer fails on every new edition. It ran the end-to-end test, which compares a fresh run with the committed output, before building that output, so the December 14, 2026 edition was fetched but never archived. That test now runs after the build and the draft. It also no longer expects the newest draft to be November 23, 2026, and it allows earlier editions' drafts to stay in `newsletter/`.
- `entries.csv` has one row per business, grouped like the business profiles. It used to group by DOL's entry name, which merged same-name businesses in different towns (Chick-fil-A in DeWitt and Fairmount) and mixed up stores whose numbering changed between reports ("STARBUCKS #2" was North Syracuse in December 2024 and Camillus in January 2025). It now has 182 rows, matching the site.
- Spin-off and indirect jobs are no longer counted as a business's own new jobs. Micron's "9,000 direct jobs and an additional 40,000 spin-off jobs" counted as 40,000 new jobs in the tables and data; it is now 9,000. "Direct and spin-off" together still count as new. The words are `jobs_indirect` in `config/facts.toml`.
- The report page's "Previous report" and "All reports" links no longer show as a two-cell table on the website; they are separated by "·", not "|".
- The table pages gave the report date as "2026-11-23"; they now write it out ("November 23, 2026").
- Company pages put DOL's words in a quote block, as the newsletter and the full report do: the latest entry, its exact wording under "What changed", and each report in the history. They were plain paragraphs, so DOL's words looked like ours.
- A quote in the newsletter that is not DOL's whole paragraph ends with a link to the business's page, such as "...and add... [Read DOL's full entry on Anheuser-Busch](...)". Quotes are cut near 220 characters (160 in "In 60 seconds") and show only the first sentence, and nothing said where the rest was. The full report quotes every paragraph whole, so its lines have no link; its "In 60 seconds" bullets do.
- "Coming up" no longer calls a future date on a business that already opened "opened": Gradiant Corp. opened its office, and spring 2027 is when it reaches 75 employees, so the line now ends "due", as the calendar does. Both use one function, `future_mark` in `cew/newsletter/sections.py`.
- Names that came out wrong in normal capitalization are corrected in `config/names.toml`: GameStop, McGraw Box Brewing, O'Reilly Auto Parts, sweetFrog, WellNow Urgent Care, Home2 Suites by Hilton, and OHB.
- The newsletter's "Happened, or old news" line names at most `[changes] max_dropped` businesses (10) and links to the full report for the rest. November 2026 listed 41 names in one paragraph. The full report still lists every one.
- The closings orange in charts is `#e5652a`, 3.37:1 against white, so it meets the 3:1 that WCAG 1.4.11 asks of chart marks. It was `#f47230`, 2.88:1.
- "How this works" says the newsletter is independent, not affiliated with or endorsed by the Department of Labor.
- The newsletter's closing links use the serial comma ("read the full report, or see the state's original PDF").
- A promised date is the next one still ahead of the report, not the first the paragraph gives. Hidden Level's "begin in March 2025 and be completed by November 2026" is now due November 2026, not overdue since March 2025. Micron is no longer "Was due January 16, 2026"; its next date is 2030. When every date has passed, the last one shows: New York Bus Sales was due September 2025 (the move), not August 2024.
- A date counts as moved only when the old paragraph did not already promise it, so a milestone passing is not an update. The old date shown comes from the same sentence: Micron's initial production "moved from ~~in 2027~~ to **in 2030**", not from 2025.
- Dollar figures and pay keep the words the report ties to them, read from the sentence's grammar (spaCy's parse) rather than word lists: "$15,000 contract" (White Pine Science & Technology Park), "$820,000 in tax breaks" (New York Bus Sales), "$13 million investment" (Anheuser-Busch), "an additional $10 an hour for working on Sundays" (Trader Joe's). Before, "$15,000" read as a project's cost and the Sunday premium as base pay. This replaces two special-case word lists.
- The website calendar leaves out entries dated before its window, as the newsletter image does. They opened as names with no mark beside them (15 rows in November 2026). Later dates still scroll into view.
- Job counts reach the noun they count when the sentence's grammar ties every word between to it: The Castle's "13 full-time and 29 part-time workers" (was "13"), Skaneateles Lodge's "34 full-time or full-time equivalent jobs" (was "34"). A figure already inside an earlier phrase is not listed twice, but still counts in totals.
- The calendar draws a date that names only a year ("in 2025", "by mid-2025") as a bar over the whole year, not a dot on December 31 that read as an exact day. A deadline already passed ("by 2025") covers the period it names instead of collapsing to one day.
- Moved dates on the calendar and timelines name the same old milestone as the newsletter's "Expected date moved" line (Micron: "moved, was in 2027", not the earlier "in 2025"), and draw the outline there.
- The website calendar's key says "Drag or scroll to see later dates", since dates before its window are left out. It said "Drag sideways or scroll to see other dates".
- Pay given as a premium ("an additional $10 an hour" for Sundays) is added to the base pay, not offered as an alternative to it.
- Building projects show their largest dollar figure, the project's cost, not the first one the report mentions (often a tax break).
- Figures that start a sentence are written in lower case mid-list ("and another 10 new jobs").
- Towns are found when DOL names the place without a county after it ("in Clay", "in the town of Manlius") or names only a site ("the Camillus Commons plaza"), from new `[known_places]` and `[landmarks]` lists in `config/places.toml`. A town fills in a missing county.
- "Coming up" includes promises such as "spring 2027" when the season starts within six months, and says how many more items are in the full report when the lists are cut short.
- The watch workflow fails, instead of reporting success, when it cannot push its commit after three tries. Its commit message separates edition ids with spaces.
- Chart alt text keeps month names capitalized ("since the report of January 22, 2025").
- `ruff` refuses to run at a version other than the one CI uses, so local checks match CI.
- The same business in a different town (a chain's second location, a project that moved) is a new entry and a dropped one, not an update. November 2026 now shows 6 updates instead of 7: Chick-fil-A in DeWitt and Chick-fil-A in Fairmount are two restaurants.
- A promised date counts as passed only 14 days after it (`[promises] grace_days`), so a date the report has not caught up with yet is not called a broken promise. Inside that window a line says "Due November 18, 2026."
- The newsletter names businesses that left because they happened, or are old news, in one line; the full report keeps a line and quote for each.
- Charts write dates with short months ("Oct 1, 2026", "Oct 2026") to save room. Text, alt text, and quotes keep full month names.
- `AGENTS.md`: instructions for AI coding agents (commands, checks, code and writing rules, with sources). `CLAUDE.md` imports it for Claude Code.
- The website calendar leaves out dates older than `[charts] recent_years` before the report's year, as the sections do.
- Scanned PDFs with no text layer are now refused as unsupported scans, instead of failing with "No 'Latest update on' date on page 1". See CONTRIBUTING.md, "Scanned PDFs".

## 0.5.0 (2026-12-04)

### Added

- Drill-down: every chart bar and point links to the employer table filtered to match, or to the employer's profile. Each chart page lists the same links as text for keyboard and screen-reader users.
- Company profile pages on the site (`docs/companies/`), linked from charts and the table.
- The table reads filters and sort order from its link and keeps the link in step; new filters for town, reason given, and status since the last edition.
- A dashed "today" line on timelines; "date passed" markers follow it.
- `config/names.toml`: company name corrections.

### Changed

- Chart pages load the chart library from the site (`docs/charts/vendor/`), not an outside server.
- "LOCKHEED MARTIN'S" is shown as "LOCKHEED MARTIN", through `config/names.toml`. Other names are used as printed.

## 0.4.0 (2026-12-01)

### Added

- Charts for each audience, all made for every edition: sector scorecard, what changed, coming up, layoffs by date, towns, project timeline, reasons, employers adding and cutting jobs. `[charts] include` picks the draft's charts (default `lead`); the rest are offered in the draft issue with alt text and captions.
- A searchable, filterable, sortable table of every entry per edition (`docs/tables/`), linked from the site and the newsletter footer.
- Job seekers' list grouped by industry, ranked by new jobs, with named roles where the report gives them and old news left out (`group_by`, `rank_by = "new_jobs"`, `recent_only`).
- `event_date` and `event_when` on each entry.

### Changed

- Jobs charts leave out projects above `megaproject_jobs` and old news (`recent_years`), and say so in the subtitle.
- Charts show company names as DOL prints them.
- The county and industry charts are no longer in the draft by default; the county chart stays on the site.

### Fixed

- "450-person workforce" and similar hyphenated sizes count as existing staff, not new jobs.
- Defense and research firms are categorized as technology, not health care.

## 0.3.0 (2026-11-28)

### Added

- Newsletter parts: charts, top stories, patterns this edition (with the reasons given for layoffs and closings) and promises to watch. `[layout] order` sets which appear and where.
- Accessible charts with Altair: openings and closings by county and industry, projects by stage, and a trend once there are three editions. PNG for the newsletter, interactive pages on the site, screen-reader labels on every bar, and the numbers written out as text.
- Each entry's stage (proposed, opened, closing, and so on), stated reason, and reason theme, from `config/events.toml`.
- List lines can show DOL's own first sentence, so each says what happened.
- AI paragraphs are also rejected for names not in their data.

### Changed

- Free model choice: text-only models, no routers, direct-answer models before reasoning models, reasoning kept short, up to 5 tries per paragraph. Notes say which model wrote what and why others failed.

### Fixed

- A reissued PDF with the same text was archived as a new edition and, because of name sorting, treated as the older one. PDFs are now compared by text too, and reissues sort after the original.

## 0.2.0 (2026-11-28)

### Added

- Newsletter drafts for each new edition (`python pipeline.py newsletter`), with six audience sections set in `newsletter.toml` and prompts in `prompts/`. Free OpenRouter models write short paragraphs. Any paragraph that uses a number not in the report is rejected. Drafts arrive as GitHub issues, ready to paste into Substack.
- Every number in an entry is classified with spaCy (`cew/facts.py`, rules in `config/facts.toml`), including number words and vague amounts. Unclassified numbers are listed in each report.
- New entry fields: town, addresses, industry category, promised date, facts.
- Company profiles (`data/companies/`), a knowledge graph (`data/graph.json`) and `docs/llms.txt`.
- Sanity checks that hold back a badly parsed edition and open an issue.
- Documentation: `docs/DATA.md`, `CONTRIBUTING.md`.

### Changed

- Entries are matched across editions by company and text, so renamed or reordered entries show as changed.
- November 2026's stated workers affected rose from 528 to 538, because the parser now reads "operates with 10 staff members".
- A leading "A" is dropped from company names at the start of a sentence ("A CHICK-FIL-A").
- The RSS feed's build date is the latest edition's date, so rebuilding changes nothing.

### Fixed

- A file in `inbox/` that is not the report, or is damaged, is moved to `inbox/rejected/` instead of failing every later run.
- Downloads retry after network and server errors.
- The workflow rebases before pushing, and warns after 45 days without a new edition.

## 0.1.0 (2026-11-28)

- First release: archive, parse, compare, report, CSV, GitHub Pages site, and RSS feed.
