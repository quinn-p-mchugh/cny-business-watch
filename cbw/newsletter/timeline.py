"""The calendar: every dated item in a report, on one timeline.

The rows come from the same functions as the newsletter's sections
(`candidates`, `blocks`, `find_events`), so the calendar never dates a
business differently from them.

Both versions open on a window (`[charts] calendar_days_back` to
`calendar_days_ahead`) and leave out entries dated before it. The
website's is interactive: it can be dragged or zoomed to later dates. The
newsletter's image shows the entries in the window and lists later ones
as text.

Each business page has its own timeline (`business_rows`,
`business_chart`): the same rows and chart, one row per change in its
story, with every earlier date of a moved promise drawn as a chain.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import TYPE_CHECKING

from cbw.changes import date_moved, deltas, previous_promise
from cbw.charts import calendar_chart
from cbw.dates import DATE_PATTERN, earliest_date
from cbw.events import stage_label
from cbw.models import DateMention, Entry, Section
from cbw.newsletter.config import full_report_settings
from cbw.newsletter.digest import Updates, blocks, candidates
from cbw.newsletter.sections import find_events, future_mark
from cbw.newsletter.select import Item, entry_status, item_date
from cbw.prose import display_name, linked, long_date, where
from cbw.templates import say

if TYPE_CHECKING:
    import altair as alt

    from cbw.charts import ChartInfo
    from cbw.knowledge import Appearance, Track
    from cbw.newsletter.config import Settings
    from cbw.newsletter.render import NewsletterInput

NAME_CHARS = 26
"""Names longer than this are cut with an ellipsis in row labels; the town follows in parentheses."""

OTHER_LANE = "Other news with a date"
"""Row title for dated entries that no section shows and no `[charts] calendar_groups` group takes."""

TITLE = "What's happening when: job fairs, hiring, layoffs, and projects"
"""The calendar's title."""


def item_span(item: Item, as_of: str) -> tuple[str, str, str]:
    """When an item happens: the first and last day it could mean, and the date in words.

    See `span_start` for where each kind of date begins.

    Args:
        item: An item.
        as_of: The report's date, ISO.

    Returns:
        (start, end, when): ISO dates and the date as the report words it;
        ("", "", "") when the item gives no date.
    """
    e = item.entry
    end = item_date(e)
    if not end:
        return "", "", ""
    if e.expected_date == end and e.expected_when:
        when = e.expected_when
    elif e.event_date == end and e.event_when:
        when = e.event_when
    else:  # a span such as "between August 3 and August 28" ends on its last day
        when = next((m.when for m in e.dates if m.date == end), long_date(end))
    return span_start(when, end, as_of), end, when[:1].upper() + when[1:]


def span_start(when: str, end: str, as_of: str) -> str:
    """The first day a date could mean, where its calendar bar begins.

    A season, month, or year covers its whole span ("in 2025" is all of
    2025, not a dot on December 31). A deadline still ahead ("by the end
    of 2026") runs from the report's date to the deadline; one already
    passed covers the period it names. An exact day is one day.

    Args:
        when: The date as the report words it, such as "spring 2027".
        end: Its last day, ISO.
        as_of: The report's date, ISO.

    Returns:
        The first day, ISO; `end` for an exact day.

    Examples:
        >>> span_start("in 2025", "2025-12-31", "2026-11-23")
        '2025-01-01'
        >>> span_start("by the end of 2026", "2026-12-31", "2026-11-23")
        '2026-11-23'
        >>> span_start("By 2025", "2025-12-31", "2026-11-23")
        '2025-01-01'
        >>> span_start("June 22, 2026", "2026-06-22", "2026-11-23")
        '2026-06-22'
    """
    if when.lower().startswith("by ") and as_of < end:
        return as_of
    match = DATE_PATTERN.search(when)
    return f"{end[:4]}-01-01" if match and match.group("year") else earliest_date(when, end)


def window(inp: NewsletterInput, settings: Settings) -> tuple[str, str]:
    """The window the calendar opens on, from `[charts] calendar_days_back` to `calendar_days_ahead`.

    Args:
        inp: Newsletter input, for the report's date.
        settings: Newsletter settings.

    Returns:
        (first, last), ISO dates.
    """
    as_of = date.fromisoformat(inp.report.report_date)
    back = timedelta(days=settings.charts.calendar_days_back)
    ahead = timedelta(days=settings.charts.calendar_days_ahead)
    return (as_of - back).isoformat(), (as_of + ahead).isoformat()


def event_items(inp: NewsletterInput, settings: Settings) -> list[tuple[Item, tuple[str, str, str]]]:
    """Dated job fairs, hearings, and other events, as the events section finds them.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings, for the event keywords.

    Returns:
        (item, (start, end, when)) for each event with a date.
    """
    if not settings.events.enabled:
        return []
    found = []
    for event in find_events(inp.report.entries):
        if event.iso:
            item = Item(event.entry, entry_status(event.entry, inp.comparison), url=inp.profile_url(event.entry.key))
            found.append((item, (event.iso, event.iso, event.when[:1].upper() + event.when[1:])))
    return found


def section_items(inp: NewsletterInput, settings: Settings, updates: Updates) -> list[tuple[str, Item]]:
    """Every item the sections show, with its section's calendar label, in section order.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings; their limits decide which items are shown.
        updates: Field-level changes.

    Returns:
        (lane, item) pairs.
    """
    pairs = []
    for audience in settings.audiences:
        items = candidates(inp, audience, settings, updates)
        found = blocks(items, audience, settings, inp.report.report_date, updates)
        pairs += [(audience.calendar_label or audience.title, i) for b in found for i in b.items]
    return pairs


def lane_order(settings: Settings) -> list[str]:
    """Every row group the calendar can show, in order, so each keeps its color from report to report.

    A `[charts] calendar_groups` group with a section's calendar title joins
    that section's group.

    Args:
        settings: Newsletter settings.

    Returns:
        Group titles: events, each section, each calendar group, then `OTHER_LANE`.
    """
    sections = [audience.calendar_label or audience.title for audience in settings.audiences]
    return list(dict.fromkeys([settings.events.title, *sections, *settings.charts.calendar_groups, OTHER_LANE]))


def other_lane(stage: str | None, groups: dict[str, tuple[str, ...]]) -> str:
    """The row group for an entry no section shows, by its stage.

    Args:
        stage: The entry's stage id, or None.
        groups: `[charts] calendar_groups`: group title to stage ids.

    Returns:
        The first group listing the stage, else `OTHER_LANE`.
    """
    return next((title for title, stages in groups.items() if stage in stages), OTHER_LANE)


def other_items(inp: NewsletterInput, shown: set[str], groups: dict[str, tuple[str, ...]]) -> list[tuple[str, Item]]:
    """Entries no section shows, grouped by stage, groups in `calendar_groups` order.

    Args:
        inp: Newsletter input.
        shown: Keys already on the calendar.
        groups: `[charts] calendar_groups`.

    Returns:
        (lane, item) pairs.
    """
    order = [*groups, OTHER_LANE]
    pairs = [
        (other_lane(e.stage, groups), Item(e, entry_status(e, inp.comparison), url=inp.profile_url(e.key)))
        for e in inp.report.entries
        if e.key not in shown
    ]
    return sorted(pairs, key=lambda pair: order.index(pair[0]))


def make_row(lane: str, item: Item, span: tuple[str, str, str], what: str) -> dict:
    """One calendar row, as `calendar_chart` takes it.

    Args:
        lane: The row group's title.
        item: The item.
        span: (start, end, when), from `item_span` or an event.
        what: What the date marks, such as "Opened" or "Proposed"; "" when
            the group title already says (job fairs and events).

    Returns:
        The row. Its "when" reads like "Opened: September 14, 2026"; the
        town goes in the row's label (see `label_rows`).
    """
    start, end, when = span
    e = item.entry
    status = item.status if item.status in ("new", "updated") else ""
    name, place = display_name(e.business), where(e)
    dated = f"{what}: {when}" if what else when
    return {
        "key": e.key, "lane": lane, "name": name, "place": place, "start": start, "end": end,
        "exact": start == end, "what": what, "date": when, "dated": dated,
        "when": dated, "status": status, "href": item.url,
        "description": describe(name, place, dated, status),
    }  # fmt: skip


def describe(name: str, place: str, dated: str, status: str) -> str:
    """A calendar item as one sentence, for the tooltip and the text version.

    Args:
        name: The business's name.
        place: Its town, or "".
        dated: What the date marks and the date, such as "Opened: October 2026".
        status: "new", "updated", "moved, was summer 2026", or "".

    Returns:
        The sentence, such as "Aquarium (Syracuse), Proposed: Fall 2026, moved, was summer 2026.".
    """
    return f"{name}{f' ({place})' if place else ''}, {dated}" + (f", {status}." if status else ".")


def with_move(row: dict, entry: Entry, old: Entry | None, before: str) -> dict:
    """A row with its date's position in the previous report, when that date moved.

    The row's status becomes "moved, was summer 2026", and it gains the
    old span ("was_start", "was_end", "was_exact") for the gray outline,
    the old date in words ("was_when"), and "was_report", the previous
    report's date in words, for the key.
    Rows dated by something other than the promised date (a job fair)
    are left as they are.

    Args:
        row: A row from `make_row`.
        entry: Its entry in this report.
        old: The same business in the previous report, or None.
        before: The previous report's date, ISO.

    Returns:
        The row, changed or not.
    """
    if old is None or not date_moved(old, entry) or entry.expected_date != row["end"]:
        return row
    was_date, was = previous_promise(old, entry)
    status = f"moved, was {was}"
    start = span_start(was, was_date, before)
    return {
        **row, "status": status, "description": describe(row["name"], row["place"], row["dated"], status),
        "ghost": True, "was_start": start, "was_end": was_date, "was_exact": start == was_date,
        "was_when": was, "was_report": long_date(before),
    }  # fmt: skip


def label_rows(rows: list[dict]) -> list[dict]:
    """Give each row its label: the name, cut to fit, then the town in parentheses.

    The town is what tells two businesses of the same name apart, so the
    label is unique on the calendar.

    Args:
        rows: Rows from `make_row`.

    Returns:
        The same rows, each with a "label" such as "Aquarium (Syracuse)",
        and the label uncut as "business", for the list under the chart.
    """
    for r in rows:
        name = r["name"] if len(r["name"]) <= NAME_CHARS else r["name"][: NAME_CHARS - 3].rstrip(" ,") + "..."
        r["label"] = f"{name} ({r['place']})" if r["place"] else name
        r["business"] = f"{r['name']} ({r['place']})" if r["place"] else r["name"]
    return rows


def dated_rows(pairs: list[tuple[str, Item, tuple[str, str, str], str]]) -> list[dict]:
    """Rows for the items that have a date, each business once, sorted by date within its group.

    Args:
        pairs: (lane, item, span, what) for every candidate item, lanes in display order.

    Returns:
        Labeled rows.
    """
    seen: set[str] = set()
    rows = []
    for lane, item, span, what in pairs:
        if span[1] and item.entry.key not in seen:
            seen.add(item.entry.key)
            rows.append(make_row(lane, item, span, what))
    lanes = list(dict.fromkeys(r["lane"] for r in rows))
    rows.sort(key=lambda r: (lanes.index(r["lane"]), r["end"]))
    return label_rows(rows)


def all_pairs(inp: NewsletterInput, settings: Settings, updates: Updates, complete: bool) -> list[tuple]:
    """Every candidate for the calendar: events, then each section's items, then (if complete) the rest.

    Args:
        inp: Newsletter input.
        settings: Settings whose limits decide which section items count.
        updates: Field-level changes.
        complete: Add every other entry, grouped by `[charts] calendar_groups`.

    Returns:
        (lane, item, span, what) tuples; "what" is the item's stage in
        words, or "" for events.
    """
    as_of = inp.report.report_date
    pairs = [(settings.events.title, item, span, "") for item, span in event_items(inp, settings)]
    sections = section_items(inp, settings, updates)
    if complete:
        shown = {item.entry.key for _, item, _, _ in pairs} | {item.entry.key for _, item in sections}
        sections += other_items(inp, shown, settings.charts.calendar_groups)
    pairs += [(lane, item, span, date_marks(item.entry, span, as_of)) for lane, item, span in
              ((lane, item, item_span(item, as_of)) for lane, item in sections)]  # fmt: skip
    return pairs


def date_marks(entry: Entry, span: tuple[str, str, str], as_of: str) -> str:
    """What an item's date marks, in a word or two, such as "Opened" or "Proposed".

    A date still ahead on an entry whose stage says it already happened
    ("opened", but "spring 2027") is a promise about something else, such
    as a second location, so it reads "Expected" rather than "Opened". A future
    date on a closing or layoff still says which ("Layoffs", "Closing").

    Args:
        entry: The entry.
        span: (start, end, when), from `item_span`.
        as_of: The report's date, ISO.

    Returns:
        The words, or "" when the entry has no stage.
    """
    if span[1] > as_of:
        return future_mark(entry.stage)
    return stage_label(entry.stage)


def overlaps(row: dict, first: str, last: str) -> bool:
    """Whether a row's dates fall at least partly within a window.

    Args:
        row: A row.
        first: The window's first day, ISO.
        last: Its last day, ISO.

    Returns:
        True if they overlap.
    """
    return row["start"] <= last and row["end"] >= first


def clipped(row: dict, first: str, last: str) -> dict:
    """A copy of a row with its bar cut to a window, for the static image.

    Args:
        row: A row.
        first: The window's first day, ISO.
        last: Its last day, ISO.

    Returns:
        The clipped copy; "when" still gives the full date in words. A
        moved date's gray outline is cut the same way, or dropped when it
        falls outside the window.
    """
    cut = {**row, "start": max(row["start"], first), "end": min(row["end"], last)}
    if row.get("ghost"):
        if row["was_start"] <= last and row["was_end"] >= first:
            cut.update(was_start=max(row["was_start"], first), was_end=min(row["was_end"], last))
        else:
            cut["ghost"] = False  # the old date is outside the image; the label still says it moved
    return cut


def image_rows(rows: list[dict], first: str, last: str) -> list[dict]:
    """The newsletter image's rows: every row that falls in the window, its bar cut to the window.

    Args:
        rows: The website's rows (every dated entry).
        first: The window's first day, ISO.
        last: Its last day, ISO.

    Returns:
        The rows in the window, clipped.
    """
    return [clipped(r, first, last) for r in rows if overlaps(r, first, last)]


def site_rows(inp: NewsletterInput, settings: Settings, updates: Updates) -> list[dict]:
    """The website's rows: every entry dated within the window or later, placed as the full report places it.

    Rows that end before the window starts (`[charts] calendar_days_back`)
    are left out: the calendar opens on the window, so they would show as
    names with no mark beside them. Later rows stay, so dragging the
    calendar forward reveals them.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings; the full report's (no limits) are used.
        updates: Field-level changes.

    Returns:
        Rows, not clipped.
    """
    first, _ = window(inp, settings)
    pairs = all_pairs(inp, full_report_settings(settings), updates, True)
    rows = dated_rows(pairs)
    rows = with_promises(rows, pairs, inp, settings)
    if inp.previous is not None:
        current, before = inp.report.by_key(), inp.previous.report_date
        rows = [with_move(r, current[r["key"]], updates.previous.get(r["key"]), before) for r in rows]
    return label_rows([r for r in rows if r["end"] >= first])


def with_promises(rows: list[dict], pairs: list[tuple], inp: NewsletterInput, settings: Settings) -> list[dict]:
    """Add each business's other promised dates, as marks on its own row.

    A row shows one date per business. When the entry promises more
    (Micron: "in 2030", "in 2033", "in 2041", "By June 2027"), each other
    promise becomes an extra row with the same label, right after the
    business's row, so it draws on the same line. Its sentence says what
    the date is for, since the label alone cannot.

    A job fair's row is about the fair, so a business shown only for its
    fair gets its own row too, where the sections or `calendar_groups`
    place it, to carry its promises.

    Args:
        rows: Rows from `dated_rows`, one per business.
        pairs: The (lane, item, span, what) candidates `dated_rows` chose from.
        inp: Newsletter input.
        settings: Newsletter settings.

    Returns:
        The rows, each followed by its extras, groups in `lane_order`.
    """
    events, as_of = settings.events.title, inp.report.report_date
    first, _ = window(inp, settings)
    own = {pair[1].entry.key: pair for pair in reversed(pairs) if pair[0] != events}
    groups = []
    for row in rows:
        entry = inp.report.by_key()[row["key"]]
        if row["lane"] != events:
            groups.append(_share_labels([row, *_extras(row, entry, as_of, first)], first))
            continue
        groups.append([row])
        if any(m.kind == "promise" for m in entry.dates):
            lane, item = (
                own[entry.key][:2]
                if entry.key in own
                else (other_lane(entry.stage, settings.charts.calendar_groups), _item(row, entry))
            )
            span = item_span(item, as_of)
            if span[1]:
                main = make_row(lane, item, span, date_marks(entry, span, as_of))
                groups.append(_share_labels([main, *_extras(main, entry, as_of, first, skip=row["end"])], first))
    order = lane_order(settings)
    groups.sort(key=lambda g: (order.index(g[0]["lane"]) if g[0]["lane"] in order else len(order), g[0]["end"]))
    return [r for g in groups for r in g]


LABEL_GAP_DAYS = 120
"""Days a business's next mark must start after the last labeled one to get its own date label.

Closer labels would print over each other, so the two share one label:
"Layoffs: March 31, 2027 and April 14, 2027"."""


def _share_labels(group: list[dict], first: str) -> list[dict]:
    """Give marks too close for a label each one label, after the last of them.

    Rows that end before the window are left alone: `site_rows` drops them,
    and a label joined onto them would be lost.

    Args:
        group: A business's row and its extras (see `with_promises`).
        first: The window's first day, ISO.

    Returns:
        The same rows; a row whose label moved on has "when" "", so it draws none.
    """
    labeled = None
    for row in sorted((r for r in group if r["end"] >= first), key=lambda r: r["start"]):
        gap = (date.fromisoformat(row["start"]) - date.fromisoformat(labeled["end"])).days if labeled else None
        if labeled is not None and gap is not None and gap < LABEL_GAP_DAYS:
            # The joined label moves to the later mark, so it starts clear of both marks.
            row["when"], row["status"] = f"{labeled['when']} and {row['date']}", labeled["status"]
            labeled["when"], labeled["status"] = "", ""
        labeled = row
    return group


def _item(row: dict, entry: Entry) -> Item:
    """An item for a business shown only for its job fair, with the fair row's status and link.

    Args:
        row: The fair's row.
        entry: The business's entry.

    Returns:
        The item.
    """
    return Item(entry, row["status"] or "listed", url=row["href"])


def _extras(row: dict, entry: Entry, as_of: str, first: str, skip: str = "") -> list[dict]:
    """Rows for an entry's promised dates other than its row's own, in the order written.

    Dates that end before the calendar's window are left out, as `site_rows` leaves out rows.

    Args:
        row: The business's row.
        entry: Its entry.
        as_of: The report's date, ISO.
        first: The window's first day, ISO.
        skip: A date already drawn on another row, such as the business's job fair, ISO.

    Returns:
        The extra rows (see `promise_row`).
    """
    drawn, extras = {row["end"], skip}, []
    for m in entry.dates:
        if m.kind == "promise" and m.date not in drawn and m.date >= first:
            drawn.add(m.date)
            extras.append(promise_row(row, entry, m, as_of))
    return extras


def promise_row(row: dict, entry: Entry, mention: DateMention, as_of: str) -> dict:
    """An extra row for one more promised date of a business, on the business's line.

    Args:
        row: The business's own row, from `make_row`.
        entry: Its entry.
        mention: The other promised date.
        as_of: The report's date, ISO.

    Returns:
        The row. It keeps the business's group, name, and link, and has no status
        (the business's own row carries "new" or "updated").
    """
    when = mention.when[:1].upper() + mention.when[1:]
    span = (span_start(mention.when, mention.date, as_of), mention.date, when)
    # A stage names one event; another promise is for something else ("would be completed in 2041").
    what = "Expected" if entry.section is Section.EXPANSIONS else date_marks(entry, span, as_of)
    dated = f"{what}: {when}" if what else when
    sentence = describe(row["name"], row["place"], dated, "")
    return {
        **row, "start": span[0], "end": span[1], "exact": span[0] == span[1], "what": what, "date": when,
        "dated": dated, "when": dated, "status": "", "extra": True,
        "description": f'{sentence} "{mention.sentence}"',
    }  # fmt: skip


def later_line(row: dict) -> str:
    """One later item as a list line: "- **Spring 2028:** [Name](link) (Town), planned (other projects), new.".

    Args:
        row: A row from `make_row`.

    Returns:
        A Markdown list line.
    """
    place = f" ({row['place']})" if row["place"] else ""
    what = f"{row['what'].lower()} ({row['lane'].lower()})" if row["what"] else row["lane"].lower()
    status = f", {row['status']}" if row["status"] else ""
    return f"- **{row['date']}:** {linked(row['name'], row['href'])}{place}, {what}{status}."


def later_notes(rows: list[dict], last: str) -> list[str]:
    """Items that start after the window, as text to print under the chart.

    Args:
        rows: The website's rows (every dated entry).
        last: The window's last day, ISO.

    Returns:
        Markdown lines: a lead-in, then one line per item, soonest first;
        none when nothing is later.
    """
    later = sorted((r for r in rows if r["start"] > last), key=lambda r: r["start"])
    if not later:
        return []
    return [say("later_than", date=long_date(last)), "", *(later_line(r) for r in later), ""]


def calendar(
    inp: NewsletterInput, settings: Settings, updates: Updates
) -> tuple[alt.TopLevelMixin, ChartInfo, alt.TopLevelMixin | None] | None:
    """The calendar for a report: the website's interactive chart, its words, and the newsletter's image.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings.
        updates: Field-level changes.

    Returns:
        (site chart, words, image chart), or None when nothing is dated.
        The image chart is None when nothing falls in the window; the
        image is then drawn from the site chart.
    """
    first, last = window(inp, settings)
    everything = site_rows(inp, settings, updates)
    if not everything:
        return None
    period = f"{long_date(first)} to {long_date(last)}"
    lanes = lane_order(settings)
    site = calendar_chart(everything, (first, last), TITLE, f"From {period}", True, lanes)
    site[1].notes = later_notes(everything, last)
    shown = image_rows(everything, first, last)
    image = calendar_chart(shown, (first, last), TITLE, f"From {period}", False, lanes) if shown else None
    return site[0], site[1], image[0] if image else None


LABEL_ROOM = 0.35
"""Years a business timeline adds after its last date, as a share of the years it covers, for the date labels."""

BUSINESS_TITLE = "{name}: what happened when"
"""A business timeline's title."""


def business_row(appearance: Appearance) -> dict:
    """One change in a business's story as a calendar row, placed at the date it gives or else its report's date.

    Every row shares one untitled group, so the chart is one timeline.

    Args:
        appearance: The report entry where the change shows.

    Returns:
        A row from `make_row`, with "report" (the report id). A row with
        no date of its own gets "reported", and its date reads "Reported
        December 19, 2024".
    """
    e, as_of = appearance.entry, appearance.report.report_date
    item = Item(e, "")
    span = item_span(item, as_of)
    if span[1]:
        row = make_row("", item, span, date_marks(e, span, as_of) or "Listed")
    else:
        row = make_row("", item, (as_of, as_of, f"Reported {long_date(as_of)}"), stage_label(e.stage) or "Listed")
        row["reported"] = True
    # The row's label already says what the date marks, so the label beside the mark gives only the date.
    return {**row, "when": row["date"], "report": appearance.report.report_id}


def business_rows(track: Track) -> list[dict]:
    """A business's timeline: one row per report where a fact changed, a moved date joined to the row it moved from.

    A report counts as a change only when a fact changed (`deltas` in
    `cbw/changes.py`), as in the newsletter. When the promised date moved
    (`with_move`), the new date replaces the old on the same row; each
    date before the last one stays as a "segment" row, so the chart draws
    the whole chain of outlines and arrows. Each main row lists its
    earlier dates in "moves": (date in words, report date in words).

    Args:
        track: The business's entries.

    Returns:
        Rows, each main row followed by its segments, labeled with what
        the date marks (made unique with the year when two rows share it).
    """
    stories: list[list[dict]] = []
    for i, appearance in enumerate(track.appearances):
        before = track.appearances[i - 1] if i else None
        if before and not deltas(before.entry, appearance.entry):
            continue
        row = business_row(appearance)
        if before is not None:
            # The label beside the mark keeps to the date, so it fits; the outline, key, and list say it moved.
            row = {**with_move(row, appearance.entry, before.entry, before.report.report_date), "status": ""}
        if row.get("ghost"):
            _join_move(stories, row)
        elif not any(s[0]["what"] == row["what"] and s[0]["end"] == row["end"] for s in stories):
            stories.append([row])
    return _story_labels(stories)


def _join_move(stories: list[list[dict]], row: dict) -> None:
    """Put a row whose date moved on the story it moved from, keeping that story's last date as a segment.

    Args:
        stories: Each story's main row, then its segments; changed in place.
        row: A row from `with_move` with "ghost".
    """
    story = next((s for s in reversed(stories) if s[0]["end"] == row["was_end"]), None)
    if story is None:  # the earlier date was never drawn: the outline stands alone
        stories.append([{**row, "moves": [(row["was_when"], row["was_report"])]}])
        return
    if story[0].get("ghost"):
        story.insert(1, {**story[0], "segment": True})
    story[0] = {**row, "moves": [*story[0].get("moves", []), (row["was_when"], row["was_report"])]}


def _story_labels(stories: list[list[dict]]) -> list[dict]:
    """Label each story's rows with what its date marks, adding the year when two stories share a label.

    Args:
        stories: Each story's main row, then its segments.

    Returns:
        The rows, flattened.
    """
    used: set[str] = set()
    rows = []
    for story in stories:
        label = story[0]["what"]
        if label in used:
            label = f"{label} ({story[0]['end'][:4]})"
        used.add(label)
        rows += [{**r, "label": label} for r in story]
    return rows


def business_chart(rows: list[dict], name: str, as_of: str) -> tuple[alt.TopLevelMixin, ChartInfo, alt.TopLevelMixin]:
    """A business's timeline chart, from its first year to a year or more past its last, so date labels fit.

    The dates shown reach the newest report's date, so the image's today
    line is always on the chart.

    Args:
        rows: Rows from `business_rows`.
        name: The business's name, for the title.
        as_of: The newest report's date, ISO.

    Returns:
        The website's chart, which readers can drag and zoom; its words;
        and the image's chart, which cannot move.
    """
    days = [d for r in rows for d in (r["start"], r["end"], r.get("was_start", ""), r.get("was_end", "")) if d]
    first, last = min(days)[:4], max(days)[:4]
    years = first if first == last else f"{first} to {last}"
    title, subtitle = BUSINESS_TITLE.format(name=name), f"Each change in the state's reports, {years}"
    final = int(max(last, as_of[:4]))
    room = max(1, math.ceil((final - int(first) + 1) * LABEL_ROOM))
    start, end = f"{first}-01-01", f"{final + room}-12-31"
    site, info = calendar_chart(rows, (start, end), title, subtitle, True)
    image, _ = calendar_chart(rows, (start, end), title, subtitle, False)
    return site, info, image
