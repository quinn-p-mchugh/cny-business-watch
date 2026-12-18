"""A searchable, sortable table of every entry in an edition, for the site.

One self-contained HTML page per edition (`docs/tables/<edition>.html`),
with no external scripts or styles. It is built for screen readers and
keyboards first: real form labels, a native table with a caption and
column headers, sort buttons that announce their state, and a live
result count. Without JavaScript the full table still shows.
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from pathlib import Path

from cew.charts import jobs_added, jobs_lost
from cew.compare import Comparison
from cew.events import stage_label
from cew.knowledge import Track
from cew.models import Edition, Entry, Section
from cew.newsletter.select import context_sentence, named_roles
from cew.prose import display_name, long_date, readable_text, report_name, where

PAGE_TITLE = "Every business"

COMPANIES_TITLE = "Business profiles"
"""Title of the table of every business across all reports (`docs/companies/index.html`)."""

INDUSTRY_NOTE = "Industry is our best guess from the report's wording; the Department of Labor does not give one."
"""Said on every table, since the Industry column and filter are ours, not DOL's."""

STILL_LISTED, OFF_THE_LIST = "Still listed", "Off the list"
"""Values of the companies table's "Latest report" filter."""


@dataclass(frozen=True)
class Listing:
    """When a business was first and last listed, for the companies table.

    Attributes:
        first: Id of the first edition that listed it.
        last: Id of the last edition that listed it.
    """

    first: str
    last: str


def _when(entry: Entry) -> tuple[str, str]:
    """The entry's date for sorting and as printed: promised date, else event date.

    Args:
        entry: An entry.

    Returns:
        (ISO date, date as printed); ("", "") when it gives none.
    """
    if entry.expected_date:
        return entry.expected_date, entry.expected_when
    return entry.event_date, entry.event_when


def _jobs(entry: Entry) -> tuple[int, str]:
    """A signed jobs figure for sorting, and its text.

    Args:
        entry: An entry.

    Returns:
        (jobs added, or minus workers affected; the figure as text).
    """
    if entry.section is Section.LAYOFFS:
        n = jobs_lost(entry)
        return -n, (f"{n:,} affected" if n else "")
    n = jobs_added(entry)
    return n, (f"{n:,} new" if n else "")


def reason_theme_label(entry: Entry) -> str:
    """The reason theme as the reasons chart labels it, or "" if no reason is given.

    Args:
        entry: An entry.

    Returns:
        The label.
    """
    return entry.reason_theme or ("Other reason" if entry.reason else "")


def row_html(entry: Entry, status: str = "", profile: str = "", listing: Listing | None = None) -> str:
    """One table row, with data attributes for filtering and sorting.

    Args:
        entry: An entry.
        status: "New", "Updated", or "Listed" since the last edition; on the
            companies table, "Still listed" or "Off the list"; or "".
        profile: Link to the employer's profile page, or "".
        listing: When the business was first and last listed; adds those
            two columns in place of What is happening, Jobs, Pay, and Date. None on an edition's table.

    Returns:
        The row's HTML.
    """
    e = html.escape
    kind = "Opening" if entry.section is Section.EXPANSIONS else "Closing"
    date_key, date_text = _when(entry)
    jobs_key, jobs_text = _jobs(entry)
    pay = "; ".join(f.phrase for f in entry.facts_of("wage"))
    roles = "; ".join(named_roles(entry))
    attrs = {
        "data-kind": kind,
        "data-category": entry.category,
        "data-county": entry.county or "Not stated",
        "data-stage": stage_label(entry.stage),
        "data-pay": "yes" if pay else "no",
        "data-date": date_key,
        "data-jobs": str(jobs_key),
        "data-company": display_name(entry.company),
        "data-town": entry.town,
        "data-theme": reason_theme_label(entry),
        "data-status": status,
    }
    if listing:
        # The entry's words, so search still finds them without the "What is happening" column.
        attrs |= {"data-first": listing.first, "data-last": listing.last, "data-text": readable_text(entry.text, entry)}
    attr_text = " ".join(f'{k}="{e(v)}"' for k, v in attrs.items())
    cells = [
        f'<th scope="row"><a href="{e(profile)}">{e(display_name(entry.company))}</a></th>'
        if profile
        else f'<th scope="row">{e(display_name(entry.company))}</th>',
        f"<td>{e(kind)}</td>",
        f'<td class="what">{e(readable_text(context_sentence(entry), entry))}'
        + (f' <span class="note">Roles: {e(roles)}.</span>' if roles else "")
        + (f' <span class="note">{e(entry.reason[:1].upper() + entry.reason[1:])}.</span>' if entry.reason else "")
        + "</td>",
        f"<td>{e(stage_label(entry.stage))}</td>",
        f"<td>{e(entry.category)}</td>",
        f"<td>{e(where(entry))}</td>",
        f'<td class="num">{e(jobs_text)}</td>',
        f"<td>{e(pay)}</td>",
        f"<td>{e(date_text)}</td>",
    ]
    if listing:
        del cells[6:9]  # jobs, pay, and date are one report's news, not a directory's
        del cells[2]  # what is happening: on the profile, a click away
        cells += [f"<td>{e(long_date(listing.first[:10]))}</td>", f"<td>{e(long_date(listing.last[:10]))}</td>"]
    return f"<tr {attr_text}>" + "".join(cells) + "</tr>"


def _options(values: list[str]) -> str:
    """<option> elements for a filter, after an "All" option.

    Args:
        values: The filter's values.

    Returns:
        HTML.
    """
    return '<option value="">All</option>' + "".join(
        f'<option value="{html.escape(v)}">{html.escape(v)}</option>' for v in values
    )


STYLE = """
/* Always light, to match the report pages and charts it is opened from. */
:root { color-scheme: light; --surface: #ffffff; --plane: #f9f9f9; --ink: #191919; --ink-2: #555555;
  --line: #e7e7e7; --accent: #1b64be; --focus: #1b64be; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--plane); color: var(--ink);
  font: 16px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
main { max-width: 1200px; margin: 0 auto; padding: 16px; }
h1 { font-size: 1.6rem; margin: 0.5rem 0; }
a { color: var(--accent); }
form { display: flex; flex-wrap: wrap; gap: 12px 16px; align-items: end; background: var(--surface);
  padding: 12px; border: 1px solid var(--line); border-radius: 8px; }
label { display: flex; flex-direction: column; font-size: 0.9rem; color: var(--ink-2); gap: 4px; }
label.check { flex-direction: row; align-items: center; gap: 8px; color: var(--ink); }
input, select, button { font: inherit; color: var(--ink); background: var(--surface);
  border: 1px solid var(--ink-2); border-radius: 6px; padding: 6px 8px; min-height: 44px; }
input[type=checkbox] { min-height: auto; width: 20px; height: 20px; }
:focus-visible { outline: 3px solid var(--focus); outline-offset: 2px; }
#count { font-weight: 600; margin: 12px 0; }
.wrap { overflow-x: auto; background: var(--surface); border: 1px solid var(--line); border-radius: 8px; }
table { border-collapse: collapse; width: 100%; min-width: 960px; }
caption { text-align: left; padding: 12px; color: var(--ink-2); }
th, td { text-align: left; vertical-align: top; padding: 10px 12px; border-top: 1px solid var(--line); }
thead th { position: sticky; top: 0; background: var(--surface); border-top: 0; white-space: nowrap; }
thead button { border: 0; background: none; padding: 0; min-height: auto; font-weight: 700; cursor: pointer; }
thead button::after { content: " \\2195"; color: var(--ink-2); }
th[aria-sort=ascending] button::after { content: " \\2191"; }
th[aria-sort=descending] button::after { content: " \\2193"; }
tbody th { font-weight: 700; }
td.num { white-space: nowrap; }
td.what { min-width: 22rem; }
.note { color: var(--ink-2); }
@media (forced-colors: active) { thead button::after { color: CanvasText; } }
"""

SCRIPT = """
(() => {
  const form = document.getElementById("filters");
  const rows = Array.from(document.querySelectorAll("tbody tr"));
  const count = document.getElementById("count");
  const body = document.querySelector("tbody");
  const filters = ["kind", "category", "county", "town", "stage", "theme", "status"]
    .filter(f => form[f]);
  let sort = "";
  function apply() {
    const q = form.q.value.trim().toLowerCase();
    let shown = 0;
    for (const row of rows) {
      const ok = (!q || (row.textContent + " " + (row.dataset.text || "")).toLowerCase().includes(q))
        && filters.every(f => !form[f].value || form[f].value.split("|").includes(row.dataset[f]))
        && (!form.pay || !form.pay.checked || row.dataset.pay === "yes");
      row.hidden = !ok;
      if (ok) shown++;
    }
    count.textContent = shown + " of " + rows.length + " " + count.dataset.noun + " shown";
    const params = new URLSearchParams();
    if (form.q.value.trim()) params.set("q", form.q.value.trim());
    for (const f of filters) if (form[f].value) params.set(f, form[f].value);
    if (form.pay && form.pay.checked) params.set("pay", "yes");
    if (sort) params.set("sort", sort);
    const query = params.toString();
    history.replaceState(null, "", query ? "?" + query : location.pathname);
  }
  function sortBy(key, asc) {
    const th = document.querySelector('thead button[data-key="' + key + '"]').closest("th");
    document.querySelectorAll("thead th").forEach(h => h.removeAttribute("aria-sort"));
    th.setAttribute("aria-sort", asc ? "ascending" : "descending");
    const numeric = key === "jobs";
    rows.sort((a, b) => {
      const x = a.dataset[key] || "", y = b.dataset[key] || "";
      if (!x && y) return 1;
      if (x && !y) return -1;
      const c = numeric ? Number(x) - Number(y) : x.localeCompare(y);
      return asc ? c : -c;
    });
    rows.forEach(r => body.appendChild(r));
    sort = key + (asc ? "-asc" : "-desc");
  }
  // Filters and sort can come from the link, so charts can open a filtered view.
  const given = new URLSearchParams(location.search);
  if (given.get("q")) form.q.value = given.get("q");
  for (const f of filters) {
    if (!given.get(f)) continue;
    // A link can ask for several values at once ("Approved|Planned"), as the
    // report's sections do. Values this edition doesn't have are dropped, and
    // the list gets a choice for the rest, such as "Approved or Planned".
    const known = Array.from(form[f].options).map(o => o.value);
    const parts = given.get(f).split("|").filter(p => known.includes(p));
    const v = parts.join("|");
    if (parts.length > 1 && !known.includes(v)) {
      const last = parts.pop();
      form[f].add(new Option(parts.join(", ") + (parts.length > 1 ? ", or " : " or ") + last, v));
    }
    if (v) form[f].value = v;
  }
  if (form.pay) form.pay.checked = given.get("pay") === "yes";
  const wanted = /^(company|kind|stage|category|jobs|date|first|last)-(asc|desc)$/.exec(given.get("sort") || "");
  if (wanted) sortBy(wanted[1], wanted[2] === "asc");
  form.addEventListener("input", apply);
  form.addEventListener("submit", e => e.preventDefault());
  form.addEventListener("reset", () => setTimeout(apply));
  for (const button of document.querySelectorAll("thead button")) {
    button.addEventListener("click", () => {
      const asc = button.closest("th").getAttribute("aria-sort") !== "ascending";
      sortBy(button.dataset.key, asc);
      apply();
    });
  }
  form.addEventListener("reset", () => { sort = ""; });
  apply();
})();
"""


def _sort_header(label: str, key: str | None) -> str:
    """A column header, with a sort button when the column can be sorted.

    Args:
        label: The column's heading.
        key: The sort key, or None if the column cannot be sorted.

    Returns:
        A <th> element.
    """
    if not key:
        return f'<th scope="col">{label}</th>'
    return f'<th scope="col"><button type="button" data-key="{key}">{label}</button></th>'


def entry_statuses(edition: Edition, comparison: Comparison | None) -> dict[str, str]:
    """Each entry's status since the last edition: "New", "Updated", or "Listed".

    Args:
        edition: The edition.
        comparison: Its comparison with the previous edition, or None.

    Returns:
        Entry key to status; empty for a first edition, which has nothing to compare.
    """
    if comparison is None or comparison.baseline:
        return {}
    added, changed = set(comparison.added), set(comparison.updated)
    return {e.key: "New" if e.key in added else "Updated" if e.key in changed else "Listed" for e in edition.entries}


COLUMNS: list[tuple[str, str | None]] = [
    ("Business", "company"), ("Type", "kind"), ("What is happening", None), ("Stage", "stage"),
    ("Industry", "category"), ("Place", None), ("Jobs (as stated)", "jobs"), ("Pay", None), ("Date", "date"),
]  # fmt: skip
"""Every table's columns: heading and sort key (None when the column cannot be sorted)."""

COMPANY_COLUMNS: list[tuple[str, str | None]] = [
    *(c for c in COLUMNS if c[0] not in ("What is happening", "Jobs (as stated)", "Pay", "Date")),
    ("First listed", "first"),
    ("Last listed", "last"),
]
"""The companies table's columns: an edition's, without the entry's news (what is happening, jobs, pay, date)."""


@dataclass(frozen=True)
class Page:
    """The parts of a table page that differ between tables.

    Attributes:
        title: Page title and heading.
        nav: HTML links above the heading.
        intro: HTML paragraph under the heading.
        status_filter: HTML for an extra filter, or "".
        caption: The table's caption text.
        noun: What a row is, plural, for the result count ("entries").
    """

    title: str
    nav: str
    intro: str
    status_filter: str
    caption: str
    noun: str


def _filters(entries: list[Entry], status_filter: str, pay: bool) -> str:
    """The filter form's fields, with choices drawn from the entries shown.

    Args:
        entries: The table's entries.
        status_filter: HTML for an extra filter, or "".
        pay: Whether to offer the "Pay stated" filter.

    Returns:
        HTML for the form's contents.
    """
    towns = sorted({e.town for e in entries if e.town})
    themes = sorted({reason_theme_label(e) for e in entries if reason_theme_label(e)})
    cats = sorted({e.category for e in entries if e.category})
    counties = sorted({e.county or "Not stated" for e in entries})
    stages = sorted({stage_label(e.stage) for e in entries if e.stage})
    pay_filter = '<label class="check"><input type="checkbox" name="pay"> Pay stated</label>\n' if pay else ""
    return f"""<label>Search<input type="search" name="q" placeholder="Name, town, words in the entry"></label>
<label>Type<select name="kind">{_options(["Opening", "Closing"])}</select></label>
<label>Industry<select name="category">{_options(cats)}</select></label>
<label>County<select name="county">{_options(counties)}</select></label>
<label>Town<select name="town">{_options(towns)}</select></label>
<label>Stage<select name="stage">{_options(stages)}</select></label>
<label>Reason given<select name="theme">{_options(themes)}</select></label>
{status_filter}
{pay_filter}<button type="reset">Clear filters</button>"""


def _page_html(page: Page, entries: list[Entry], columns: list[tuple[str, str | None]], rows: str) -> str:
    """A complete, self-contained table page.

    Args:
        page: The parts that differ between tables.
        entries: The entries in the rows, for the filters' choices.
        columns: Column headings and sort keys.
        rows: The rows' HTML.

    Returns:
        A complete HTML document.
    """
    e = html.escape
    headers = "".join(_sort_header(label, key) for label, key in columns)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(page.title)}</title>
<style>{STYLE}</style>
</head>
<body>
<main>
<p>{page.nav}</p>
<h1>{e(page.title)}</h1>
{page.intro}
<form id="filters" role="search" aria-label="Filter {e(page.noun)}">
{_filters(entries, page.status_filter, any(label == "Pay" for label, _ in columns))}
</form>
<p id="count" role="status" aria-live="polite" data-noun="{e(page.noun)}">{len(entries)} {e(page.noun)}</p>
<div class="wrap" role="region" aria-labelledby="caption" tabindex="0">
<table>
<caption id="caption">{e(page.caption)}
Use the column buttons to sort.</caption>
<thead><tr>{headers}</tr></thead>
<tbody>
{rows}
</tbody>
</table>
</div>
</main>
<script>{SCRIPT}</script>
</body>
</html>
"""


def table_page(
    edition: Edition,
    back_link: str,
    comparison: Comparison | None = None,
    profiles: dict[str, str] | None = None,
    since: str = "",
) -> str:
    """Build an edition's table page.

    Args:
        edition: The edition.
        back_link: Relative link to the edition's report page.
        comparison: The edition compared with the previous one, for the status filter.
        profiles: Entry key to company profile slug, for links on employer names.
        since: The previous report's date (ISO), to name it on the status filter.

    Returns:
        A complete HTML document.
    """
    e = html.escape
    profiles = profiles or {}
    statuses = entry_statuses(edition, comparison)
    entries = [x for x in edition.entries if x.section is not Section.LABOR_DISPUTES]
    status_filter = (
        f"<label>Since the {e(f'report of {long_date(since)}' if since else 'previous report')}"
        f'<select name="status">{_options(["New", "Updated", "Listed"])}</select></label>'
        if statuses
        else ""
    )
    rows = "\n".join(
        row_html(x, statuses.get(x.key, ""), f"../companies/{profiles[x.key]}.html" if x.key in profiles else "")
        for x in entries
    )
    page = Page(
        title=f"{PAGE_TITLE} in the report of {long_date(edition.edition_date)}",
        nav=f"""<a href="{e(back_link)}#charts">Back to the charts</a> ·
<a href="{e(back_link)}">{e(report_name(edition))}</a> ·
<a href="../companies/">All business profiles</a>""",
        intro=f"""<p>Every opening and closing in the New York State Department of Labor's report of
{e(long_date(edition.edition_date))}.
Search, filter, and sort to find the employers that matter to you. Figures are as the report states them;
many entries give none. {INDUSTRY_NOTE}</p>""",
        status_filter=status_filter,
        caption=f"Entries in the report of {long_date(edition.edition_date)}.",
        noun="entries",
    )
    return _page_html(page, entries, COLUMNS, rows)


def companies_page(tracks: list[Track], latest_edition: str) -> str:
    """Build the table of every business the reports have listed, one row per business.

    Each row shows the business's latest entry, with when it was first and
    last listed. Labor disputes are left out, as on an edition's table.

    Args:
        tracks: Company tracks.
        latest_edition: Id of the newest edition.

    Returns:
        A complete HTML document.
    """
    e = html.escape
    shown = sorted(
        (t for t in tracks if t.latest.section is not Section.LABOR_DISPUTES),
        key=lambda t: display_name(t.latest.company).lower(),
    )
    rows = "\n".join(
        row_html(
            t.latest,
            STILL_LISTED if t.last_seen == latest_edition else OFF_THE_LIST,
            f"{t.slug}.html",
            Listing(t.first_seen, t.last_seen),
        )
        for t in shown
    )
    latest = long_date(latest_edition[:10])
    page = Page(
        title=COMPANIES_TITLE,
        nav='<a href="../">Back to the home page</a>',
        intro=f"""<p>Every business the reports have listed, {len(shown)} in all, as of the latest report
({e(latest)}). Each row shows where the business stood in the last report that listed it.
Select a name to see what the reports say about it and how that changed from one report to the next.
{INDUSTRY_NOTE}</p>""",
        status_filter=f'<label>Latest report<select name="status">{_options([STILL_LISTED, OFF_THE_LIST])}'
        "</select></label>",
        caption=f"Every business listed in any report, with its latest entry, as of {latest}.",
        noun="businesses",
    )
    return _page_html(page, [t.latest for t in shown], COMPANY_COLUMNS, rows)


def _with_footer(page: str, footer: str) -> str:
    """Add the site footer to a table page.

    Args:
        page: The page's HTML.
        footer: HTML for the end of the page, or "".

    Returns:
        The page with the footer.
    """
    return page.replace("</main>", f"{footer}\n</main>", 1) if footer else page


def write_companies_table(docs: Path, tracks: list[Track], latest_edition: str, footer: str = "") -> Path:
    """Write the companies table as the company profiles' index page.

    Args:
        docs: The `docs/` folder.
        tracks: Company tracks.
        latest_edition: Id of the newest edition.
        footer: HTML added at the end of the page, such as the site footer.

    Returns:
        The page's path.
    """
    path = docs / "companies" / "index.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_with_footer(companies_page(tracks, latest_edition), footer), encoding="utf-8")
    return path


def table_link(edition_id: str) -> str:
    """Markdown linking an edition's site page to its table.

    Args:
        edition_id: The edition.

    Returns:
        A paragraph with the link.
    """
    return f"**[Search, filter, and sort every business in this report](../tables/{edition_id}.html)**\n\n"


def write_table(
    docs: Path,
    edition: Edition,
    comparison: Comparison | None = None,
    profiles: dict[str, str] | None = None,
    footer: str = "",
    since: str = "",
) -> Path:
    """Write an edition's table page.

    Args:
        docs: The `docs/` folder.
        edition: The edition.
        comparison: Its comparison with the previous edition, for the status filter.
        profiles: Entry key to company profile slug.
        footer: HTML added at the end of the page, such as the site footer.
        since: The previous report's date (ISO), to name it on the status filter.

    Returns:
        The page's path.
    """
    folder = docs / "tables"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{edition.edition_id}.html"
    page = table_page(edition, f"../editions/{edition.edition_id}.html", comparison, profiles, since)
    path.write_text(_with_footer(page, footer), encoding="utf-8")
    return path
