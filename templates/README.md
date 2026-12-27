# Page templates

The wording and layout of the website's pages and the newsletter. Edit a file here to change what a page says or how it's laid out; no Python needed. `python pipeline.py build` fills them in and writes `site/`; `python pipeline.py newsletter` writes the newsletter from the same files.

After you edit a page template on `main`, the **Rebuild site** workflow runs `build`, tests the result, commits it, and publishes it. Pull before your next local edit. If the run fails, nothing is published. Edits under `newsletter/` are not rebuilt this way: run both commands and commit what they write.

They're [Jinja templates](https://jinja.palletsprojects.com/en/stable/templates/). Ordinary text is printed as it is. A few marks are Jinja's:

- `{{ latest_date }}` is a value the code fills in, such as a date or a count. The comment at the top of each file lists its values and what each one means.
- `{% if subscribe_url %} ... {% endif %}` prints the text between only when the value isn't empty. `{% for report in reports %} ... {% endfor %}` repeats it for each item.
- `{# ... #}` is a note for editors. It never reaches the page.
- In `newsletter/layout.md`, `{{ part("hiring") }}` is a whole section the code builds from the report, and `{% call part("hiring") %} ... {% endcall %}` puts the words between under that section's heading. A section with nothing to show this time prints nothing, words included.

| File | Page |
|---|---|
| `home.md` | The home page, `site/index.md` |
| `about.md` | The About page, `site/about.md` |
| `links.md` | Outside links the home and About pages share |
| `report.md` | The frame around each report's page, `site/reports/<date>.md`. The report itself is the newsletter, drawn by the same code and the `newsletter/` templates, so the two can't disagree. |
| `newsletter/layout.md` | The newsletter and each report page, top to bottom: the title, links to other reports, the tagline, one line for each part the code builds (such as `{{ part("brief") }}`), the sentence under each section's heading, and the end (the note on who makes it, "How this works", sources, links, the AI note). Move a part's line to move the part, or delete it to leave the part out. A part inside `{% if full %}` shows only on the report page; `{% if not full %}`, only in the newsletter. |
| `newsletter/sentences.md` | The newsletter's fixed sentences and headings, one macro each, such as "In 60 seconds", the counts since the last report, "Coming up", "Other news", and "Off the list". Section titles are in `config/newsletter.toml`; the notes under them are in `newsletter/layout.md`. |
| `newsletter/charts.md` | Chart images in the newsletter, and the list of extra charts written beside each draft (`newsletter/<date>-charts.md`) |
| `business/page.md` | Each business's page, `site/businesses/<slug>.md` |
| `business/index.md` | The plain list of business pages that `llms.txt` points to |
| `table/report.html`, `table/businesses.html`, `table/reports.html` | The searchable tables of one report, of every business, and of all reports (`site/reports/index.html`); all share `table/base.html`, `table/macros.html`, `table/table.css`, and `table/table.js` |
| `chart/page.html` | Each interactive chart, with `chart/chart.css` and `chart/chart.js` |
| `chart/embed.html` | A chart in a page: the frame, then its numbers as a collapsed list with business names linked |
| `feed.xml` | The RSS feed |
| `llms.txt` | The index of data files for AI tools |
| `footer.html` | The footer on every page. Links in it can be written the Markdown way. |
| `jekyll/default.html` | The page layout GitHub Pages wraps every Markdown page in, and, on report and business pages, the script that adds a link icon ("Copy link to section" or "Copy link to entry") to each heading and business's line and opens a fold when a link points into it. It's written in Jekyll's own template language and copied as it is. |

What stays in the code: every number, date, and link, the sentences built from the report's facts (such as "Expected date moved from ~~March 2027~~ to **April 2027**"), and the sentences built from each business's facts in the newsletter (pay, jobs, stage). Those come from one function each, so the site and the newsletter can't disagree (see AGENTS.md, "One source for every number").

Things to know:

- In `.html` and `.xml` files, values are escaped, so a business name with `&` or `<` can't break the page. A value marked `| safe` is HTML the code already built.
- In `home.md`, the two spaces at the end of the lines of the office's address are line breaks. Keep them.
- The rules in AGENTS.md, "Writing that gets published", apply here too: no em dashes, curly apostrophes, or ellipsis characters, and the serial comma. The tests check the built pages.
