"""The scannable newsletter: one line per business, changes first.

Each line starts with the business and its town, since readers of a list
mostly see its first words. Then comes what changed since the last report
(for updated items), the figures a reader acts on (pay, jobs, workers,
dollars), the report's own first sentence, and a date or next step.

Lines sit under "🆕 New", "🔄 Updated", and "Still listed" labels, or show
the status after the town ("**Carvana (Cicero)**, 🆕 New") where there is
no label. An item counts as updated only when a fact changed (see
`cbw.changes`), not when the report merely reworded its paragraph.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import TYPE_CHECKING
from urllib.parse import urlencode

from cbw.changes import DONE_STAGES, change_text, is_pending, largest_phrase, word_diff
from cbw.charts import is_recent
from cbw.compare import same_text
from cbw.dates import OVERDUE_GRACE_DAYS, is_overdue, split_sentences
from cbw.events import stage_label
from cbw.models import Entry, Report
from cbw.newsletter.config import StatusMarks
from cbw.newsletter.sections import find_events, more_line
from cbw.newsletter.select import (
    STATUS_ORDER,
    Item,
    Ranker,
    entry_status,
    in_window,
    item_date,
    matches,
    named_roles,
)
from cbw.newsletter.writer import fill
from cbw.prose import (
    display_name,
    entry_anchor,
    linked,
    long_date,
    name_and_place,
    pay_phrase,
    quoted,
    readable_text,
    reason_phrase,
    upper_first,
    where,
)
from cbw.templates import say

if TYPE_CHECKING:
    from cbw.newsletter.config import Audience, Group, Settings, TableView
    from cbw.newsletter.render import NewsletterInput

SENTENCE_CHARS = 220
"""The report's sentence on a line is cut at a word near this length."""

NEXT_STEP_PHRASES = (
    "planning board", "zoning board", "town board", "village board", "city council", "common council",
    "public hearing", "site plan", "variance", "permit application", "building permit", "is reviewing",
    "are reviewing", "under review",
    "seeking approval", "will apply", "will vote", "approval",
)  # fmt: skip
"""A later sentence with one of these phrases says what a project waits on."""


DONE = frozenset(DONE_STAGES)
"""Stages that mean the event already happened, whatever date the item gives."""


def is_upcoming(entry: Entry, as_of: str) -> bool:
    """Whether an item is still ahead: dated on or after the report, and not already done.

    "Closed its store in January 2025" in a January 22 report is dated
    January 31 but has happened.

    Args:
        entry: An entry.
        as_of: The report's date, ISO.

    Returns:
        True if the item is still ahead.
    """
    when = item_date(entry)
    if when < as_of:
        return False
    return not (entry.stage in DONE and when[:7] == as_of[:7])


def _too_old(entry: Entry, group: Group, as_of: str) -> bool:
    """Whether an item is dated more than the group's `max_age_days` before the report.

    For a group matched by phrases, the date of the matching sentence
    counts: a job fair on October 21 is recent even when the project it
    belongs to was promised for January.

    Args:
        entry: An entry.
        group: The group, for its `max_age_days` and phrases.
        as_of: The report's date, ISO.

    Returns:
        True if the item is dated too long before the report for this group.
    """
    if not group.max_age_days:
        return False
    dated = [e.iso for e in find_events([entry], group.phrases) if e.iso] if group.phrases else []
    when = max(dated, default="") or item_date(entry)
    return bool(when) and when < (date.fromisoformat(as_of) - timedelta(days=group.max_age_days)).isoformat()


@dataclass
class Updates:
    """Which businesses changed since the last report, and how.

    Attributes:
        text: Current key to a sentence saying what changed.
        wording_only: Current keys whose paragraph changed but no fact did.
        previous: Current key to the matching entry in the previous report.
    """

    text: dict[str, str] = field(default_factory=dict)
    wording_only: list[str] = field(default_factory=list)
    previous: dict[str, Entry] = field(default_factory=dict)


def find_updates(inp: NewsletterInput, redline: bool) -> Updates:
    """Compare every matched business with the previous report, fact by fact.

    Args:
        inp: Newsletter input.
        redline: Strike through old values and bold new ones.

    Returns:
        The updates; empty on a first report.
    """
    updates = Updates()
    if inp.previous is None or inp.comparison.baseline:
        return updates
    before = inp.previous.by_key()
    updated = set(inp.comparison.updated)
    for entry in inp.report.entries:
        old = before.get(inp.comparison.matches.get(entry.key, ""))
        if old is None:
            continue
        updates.previous[entry.key] = old
        if entry.key in updated:
            updates.text[entry.key] = change_text(old, entry, redline)
    updates.wording_only = list(inp.comparison.reworded)
    return updates


def _jobs_new(entry: Entry, limit: int) -> list[str]:
    """New-jobs phrases, with construction jobs marked as temporary.

    Args:
        entry: An entry.
        limit: Most phrases.

    Returns:
        Phrases such as "330 temporary construction jobs".
    """
    phrases = []
    for f in entry.shown_facts("jobs_new")[:limit]:
        phrase = f.phrase
        if "construction" in phrase.lower() and "temporary" not in phrase.lower():
            phrase = phrase.replace("construction", "temporary construction", 1)
        phrases.append(phrase)
    return phrases


def _employs(entry: Entry) -> list[str]:
    """Existing staff as "employs 51", from the first such figure.

    Args:
        entry: An entry.

    Returns:
        A one-item list such as ["employs 51"], or an empty list.
    """
    values = [f.value for f in entry.facts_of("jobs_existing") if f.value]
    return [f"employs {int(values[0]):,}"] if values else []


def _money(entry: Entry) -> list[str]:
    """The largest dollar figure, usually the project's cost.

    Args:
        entry: An entry.

    Returns:
        A one-item list such as ["$130 million"], or an empty list.
    """
    phrase = largest_phrase(entry, "money")
    return [readable_text(phrase, entry)] if phrase else []


FIGURES = {
    "wage": lambda e, n: [pay_phrase(e).removeprefix("pay of ")] if e.facts_of("wage") else [],
    "jobs_new": _jobs_new,
    "jobs_existing": lambda e, n: _employs(e),
    "jobs_lost": lambda e, n: [f"{e.workers_affected:,} workers affected"] if e.workers_affected else [],
    "money": lambda e, n: _money(e),
    "role": lambda e, n: named_roles(e)[:1],
    "warn": lambda e, n: ["WARN notice filed"] if e.warn_notice else [],
}
"""How each figure field of an audience becomes phrases, in the order the audience lists them."""


def figures(entry: Entry, fields: tuple[str, ...], limit: int = 2) -> list[str]:
    """The figures a reader acts on, labeled by what they count.

    Args:
        entry: An entry.
        fields: The audience's fields, in order; fields that are not
            figures are skipped.
        limit: Most phrases per field.

    Returns:
        Phrases such as "$17 to $35 an hour" or "employs 51", without repeats.
    """
    found = [p for name in fields if name in FIGURES for p in FIGURES[name](entry, limit) if p]
    return list(dict.fromkeys(found))


def short_sentence(entry: Entry, limit: int = SENTENCE_CHARS) -> str:
    """The report's first sentence, readable, cut at a word boundary if long.

    Args:
        entry: An entry.
        limit: Length to cut near.

    Returns:
        The sentence.
    """
    sentences = split_sentences(entry.text)
    text = readable_text(sentences[0] if sentences else entry.text, entry)
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",;") + "..."


def full_entry_link(item: Item, quote: str) -> str:
    """A link to the business page after a quote that is not DOL's whole paragraph, or "".

    Args:
        item: The item; its url is the business page.
        quote: The quote as shown.

    Returns:
        " [Read the full entry on Carvana](...)", or "" when the quote is
        the whole paragraph or there is no page.
    """
    whole = readable_text(item.entry.text, item.entry)
    if not item.url or " ".join(quote.split()) == " ".join(whole.split()):
        return ""
    return say("full_entry_link", name=display_name(item.entry.business), url=item.url)


def next_step(entry: Entry) -> str:
    """A later sentence saying what a project waits on, such as a board review, or "".

    Args:
        entry: An entry.

    Returns:
        The sentence, made readable, or "".
    """
    for sentence in split_sentences(entry.text)[1:]:
        if any(p in sentence.lower() for p in NEXT_STEP_PHRASES):
            return readable_text(sentence, entry)
    return ""


def _extras(entry: Entry, fields: tuple[str, ...], said: str, as_of: str, grace_days: int) -> list[str]:
    """Reason, date, and next step, when asked for and not already said.

    Args:
        entry: An entry.
        fields: The audience's fields; only reason, expected, and next_step are used.
        said: Text already on the line, so nothing is repeated.
        as_of: The report's date, ISO.
        grace_days: Days after a promised date before it counts as passed.

    Returns:
        Sentences such as "Reason given: a contract loss." or "Expected
        March 2027."; a passed date goes on the warning line instead
        (`LineStyle.warning`).
    """
    extra = []
    if "reason" in fields and entry.reason and entry.reason not in said:
        extra.append(say("reason", phrase=reason_phrase(entry.reason)))
    overdue = _passed(entry, as_of, grace_days)
    if "expected" in fields and entry.expected_when and not overdue and entry.expected_when not in said:
        extra.append(say("expected", when=entry.expected_when))
    if "next_step" in fields:
        step = next_step(entry)
        if step and step not in said:
            extra.append(say("next_step", step=step))
    return extra


def _passed(entry: Entry, as_of: str, grace_days: int) -> bool:
    """Whether the entry's promised date passed more than `grace_days` before the report.

    Args:
        entry: An entry.
        as_of: The report's date, ISO.
        grace_days: Days after a promised date before it counts as passed.

    Returns:
        True when it has a promised date and it passed.
    """
    return bool(entry.expected_when) and is_overdue(entry.expected_date, as_of, grace_days)


@dataclass(frozen=True)
class LineStyle:
    """How lines are written: the newsletter's way, or the full report's.

    Attributes:
        as_of: The report's date, ISO.
        marks: Status marks.
        updates: Field-level changes since the last report.
        full: True for the full report: quote whole paragraphs (with the
            words that changed since the last report marked), give unchanged
            businesses full lines, and anchor each line for links.
        grace_days: Days after a promised date before a line calls it passed.
        stale_days: Days unchanged before a line warns that it may be old news.
    """

    as_of: str
    marks: StatusMarks = field(default_factory=StatusMarks)
    updates: Updates = field(default_factory=Updates)
    full: bool = False
    grace_days: int = OVERDUE_GRACE_DAYS
    stale_days: int = 365

    def stale_since(self, item: Item) -> str:
        """The report an unchanged business has been unchanged since, when that is longer than `stale_days`.

        Args:
            item: The item.

        Returns:
            The date in words, such as "December 19, 2024", or "".
        """
        if not item.since:
            return ""
        days = (date.fromisoformat(self.as_of) - date.fromisoformat(item.since)).days
        return long_date(item.since) if days > self.stale_days else ""

    def warning(self, item: Item, fields: tuple[str, ...]) -> str:
        """A line under the business when it may be old news: its promised date passed, or it has long been unchanged.

        Args:
            item: The item.
            fields: What the line shows; a passed date is said only when
                "expected" is among them, as before.

        Returns:
            "*⚠ Was expected by 2025. Unchanged since the report of December
            19, 2024.*", either half alone, or "" when neither applies.
        """
        e = item.entry
        passed = e.expected_when if "expected" in fields and _passed(e, self.as_of, self.grace_days) else ""
        since = self.stale_since(item)
        return say("warning", passed=passed, since=since) if passed or since else ""

    def quote(self, entry: Entry) -> str:
        """The report's words for an entry: its first sentence, or in the full report its whole paragraph.

        In the full report, a paragraph that changed since the last report
        shows removed words struck through and added words in bold.

        Args:
            entry: An entry.

        Returns:
            The quote's text.
        """
        if not self.full:
            return short_sentence(entry)
        text = readable_text(entry.text, entry)
        old = self.updates.previous.get(entry.key)
        if old is None or same_text(old.text, entry.text):
            return text
        return word_diff(readable_text(old.text, old), text, shorten=False)

    def line(self, item: Item, fields: tuple[str, ...], show_status: bool = True) -> str:
        """One business as a Markdown list item.

        Args:
            item: The item; its status is "new", "updated", or "listed".
            fields: What to show, from the audience.
            show_status: False when the line sits under a status label already.

        Returns:
            Two lines: the business and what a reader acts on, then the report's
            words quoted under it, for example
            "- **Carvana (Cicero)**, 🆕 New: $17 to $35 an hour; 200 full-time jobs."
            and, indented under it, > "Online used-car retailer Carvana plans ..."
        """
        head, parts, quote = self._pieces(item, fields, show_status)
        return _with_quote(f"- {head}", parts, quote, self.warning(item, fields))

    def folded(self, item: Item, fields: tuple[str, ...]) -> str:
        """One business as a line that opens to the report's words, for the full report's unchanged businesses.

        Args:
            item: The item.
            fields: What to show, from the audience.

        Returns:
            A `<details>` block: the line, with the warning on its own line
            under it, always shown; inside it, the report's paragraph quoted.
        """
        head, parts, quote = self._pieces(item, fields, show_status=False)
        note = self.warning(item, fields)
        summary = head + (": " + " ".join(parts) if parts else "") + (f"<br>{note}" if note else "")
        return fold(summary, [f"> {quote}"])

    def _pieces(self, item: Item, fields: tuple[str, ...], show_status: bool) -> tuple[str, list[str], str]:
        """What a line is made of: its head, the sentences after it, and the quote.

        Args:
            item: The item.
            fields: What to show, from the audience.
            show_status: False when the line sits under a status label already.

        Returns:
            The head (with the full report's anchor), the sentences, and the
            quote: DOL's words in quote marks, then a link to the full entry
            when the newsletter shortens them.
        """
        e = item.entry
        quote = self.quote(e)
        link = "" if self.full else full_entry_link(item, quote)
        update = self.updates.text.get(e.key, "") if item.status == "updated" else ""
        parts = [update] if update else []
        figs = figures(e, fields)
        if figs:
            text = "; ".join(figs)
            parts.append(upper_first(text) + ".")
        parts += _extras(e, fields, " ".join([*parts, quote]), self.as_of, self.grace_days)
        return (anchor_span(e) if self.full else "") + _head(item, self.marks, show_status), parts, quoted(quote) + link


def anchor_span(entry: Entry) -> str:
    """An empty element that marks a business's line on the report page, for links to it.

    The website's script (`templates/jekyll/default.html`) adds a "Copy link"
    mark after the line, and opens the fold the line is in when a link
    points to it.

    Args:
        entry: The business's entry.

    Returns:
        HTML, such as `<span id="entry-trader-joe"></span>`.
    """
    return f'<span id="{entry_anchor(entry)}"></span>'


FOLD_STYLE = "margin: 0 0 0.75em 2em"
"""A fold's indent and the space under it, as a bullet has on the website."""

SUMMARY_STYLE = "list-style-position: outside"
"""Hangs a fold's arrow outside its text, like a bullet."""


def fold(summary: str, body: list[str]) -> str:
    """A line that opens to more, as an HTML `<details>` block the website's Markdown reader fills in.

    `markdown="span"` and `markdown="1"` tell kramdown, which GitHub Pages
    uses, to read the Markdown inside the HTML. The styles indent the
    block and space it like a bullet, with the arrow hanging outside the
    text, so a line that wraps lines up under the name, as a bullet's does.

    Args:
        summary: The line always shown, in Markdown.
        body: The paragraphs shown when it is opened, in Markdown.

    Returns:
        The block, ending with a blank line.
    """
    inside = "\n\n".join(body)
    return (
        f'<details markdown="1" style="{FOLD_STYLE}">'
        f'<summary markdown="span" style="{SUMMARY_STYLE}">{summary}</summary>\n\n{inside}\n\n</details>\n'
    )


def line(item: Item, fields: tuple[str, ...], as_of: str) -> str:
    """One business as a newsletter line, with no changes to compare; see `LineStyle.line`.

    Args:
        item: The item.
        fields: What to show, from the audience.
        as_of: The report's date, ISO.

    Returns:
        The Markdown list item.
    """
    return LineStyle(as_of).line(item, fields)


def _with_quote(head: str, parts: list[str], sentence: str, note: str = "") -> str:
    """A list line, then the report's sentence as a quote inside the same list item.

    Args:
        head: The line's start, such as "- **Carvana (Cicero)**".
        parts: Sentences after the head.
        sentence: The report's words, quoted under the line.
        note: A note on its own line right under the line, in the same
            paragraph (a hard line break: two spaces, which both GitHub and
            the site's kramdown read), or "" for none.

    Returns:
        The list item, with the quote indented inside it.
    """
    first = head + (": " + " ".join(parts) if parts else "")
    if note:
        first += f"  \n  {note}"
    return f"{first}\n\n  > {sentence}"


def _head(item: Item, marks: StatusMarks | None, show_status: bool = True) -> str:
    """The business, its town, and its status: "**Carvana (Cicero)**, 🆕 New".

    Args:
        item: The item.
        marks: Status marks; the defaults when None.
        show_status: False when a status label above already says it.

    Returns:
        Markdown.
    """
    head = name_and_place(item.entry, item.url)
    if show_status and item.status in ("new", "updated"):
        head += f", {(marks or StatusMarks()).tag(item.status)}"
    return head


def status_lines(items: list[Item], fields: tuple[str, ...], style: LineStyle, compare: bool) -> list[str]:
    """A subsection's items under status labels, changes first.

    New and updated businesses get a full line each, under a bold "🆕 New"
    or "🔄 Updated" label. In the newsletter, businesses with no change
    share one line of names, since the reader has seen them before; the
    full report gives them full lines too.

    Args:
        items: The subsection's items, in order.
        fields: What each line shows.
        style: How lines are written; `style.marks.style` picks labels or parent bullets.
        compare: False on a first report, when nothing can be new or
            updated; every item then gets a full line and no label.

    Returns:
        Markdown lines.
    """
    if not compare:
        return [style.line(i, fields) for i in items]
    marks = style.marks
    groups = [(s, [i for i in items if i.status == s]) for s in ("new", "updated", "listed")]
    lines: list[str] = []
    for status, group in groups:
        if not group:
            continue
        if status == "listed" and not style.full:
            text = f"**{marks.tag('listed')}:** {_names(group, style)}."
            lines += [f"- {text}"] if marks.style == "bullets" else ([""] if lines else []) + [text]
            continue
        if status == "listed":  # the full report: each opens to its paragraph
            lines += [
                *([""] if lines else []),
                f"**{marks.tag(status)}**",
                "",
                *(style.folded(i, fields) for i in group),
            ]
            continue
        body = [style.line(i, fields, show_status=False) for i in group]
        if marks.style == "bullets":
            lines.append(f"- **{marks.tag(status)}**")
            lines += ["  " + x if x else x for b in body for x in b.split("\n")]
        else:
            lines += [*([""] if lines else []), f"**{marks.tag(status)}**", "", *body]
    return lines


def _names(items: list[Item], style: LineStyle | None = None) -> str:
    """Names (linked to their pages) and towns, joined: "Micron Technology Inc. (Clay), Rite Aid (Liverpool)".

    Args:
        items: Items to name.
        style: When given, a business unchanged for longer than its
            `stale_days` says since when: "Interstate 81 (Syracuse, ⚠
            unchanged since December 19, 2024)".

    Returns:
        The names, comma-separated.
    """
    return ", ".join(
        linked(display_name(i.entry.business), i.url)
        + say("place_and_since", place=where(i.entry), since=style.stale_since(i) if style else "")
        for i in items
    )


@dataclass(frozen=True)
class Block:
    """A subsection's items, ready to list.

    Attributes:
        title: The heading, or "" for none.
        items: Items to list.
        hidden: How many more fit but were cut.
    """

    title: str
    items: list[Item]
    hidden: int = 0


def candidates(inp: NewsletterInput, audience: Audience, settings: Settings, updates: Updates) -> list[Item]:
    """Every item that fits an audience's filters and date window, before limits.

    Args:
        inp: Newsletter input.
        audience: The audience.
        settings: Newsletter settings.
        updates: Field-level changes since the last report.

    Returns:
        Items in report order.
    """
    report: Report = inp.report
    year = int(report.report_date[:4])
    items = [
        Item(e, entry_status(e, inp.comparison), inp.tracks.get(e.key), inp.profile_url(e.key))
        for e in report.entries
        if matches(e, audience, settings)
    ]
    if audience.recent_only:
        items = [i for i in items if is_recent(i.entry, year, settings.charts.recent_years, i.since)]
    return [i for i in items if in_window(i, audience, report.report_date)]


def _ordered(items: list[Item], group: Group | None, audience: Audience, ranker: Ranker) -> list[Item]:
    """Dated groups soonest (or latest) first; others new, updated, then the rest, most important first.

    Args:
        items: A group's items.
        group: The group, or None for an audience without groups.
        audience: The audience, for the figure that sizes its items.
        ranker: Orders items by importance.

    Returns:
        The items in display order.
    """
    if group and group.when == "upcoming":
        return sorted(items, key=lambda i: item_date(i.entry))
    if group and group.when == "past":
        dated = sorted((i for i in items if item_date(i.entry)), key=lambda i: item_date(i.entry), reverse=True)
        return dated + [i for i in items if not item_date(i.entry)]
    return sorted(items, key=lambda i: ranker.key(i, audience.rank_by))


def _caps(group: Group | None, audience: Audience, settings: Settings) -> dict[str, int]:
    """Limits per status: the group's, else the audience's, else the newsletter's.

    Args:
        group: The group, or None.
        audience: The audience.
        settings: Newsletter settings.

    Returns:
        Limit by status: {"new": ..., "updated": ..., "listed": ...}.
    """

    def pick(name: str) -> int:
        """The first limit set, from the most specific level.

        Args:
            name: The setting, such as "max_new".

        Returns:
            The limit.
        """
        return (getattr(group, name, 0) if group else 0) or getattr(audience, name) or getattr(settings, name)

    return {"new": pick("max_new"), "updated": pick("max_updated"), "listed": pick("max_listed")}


def _limited(ordered: list[Item], caps: dict[str, int]) -> tuple[list[Item], int]:
    """Keep each status up to its limit, in order; return the kept items and how many were cut.

    Args:
        ordered: Items in display order.
        caps: Limit by status (see `_caps`).

    Returns:
        (kept items, how many more to mention in "And N more").
    """
    kept: list[Item] = []
    seen: Counter[str] = Counter()
    for item in ordered:
        seen[item.status] += 1
        if seen[item.status] <= caps[item.status]:
            kept.append(item)
    return kept, len(ordered) - len(kept)


def blocks(
    items: list[Item], audience: Audience, settings: Settings, as_of: str, updates: Updates | None = None
) -> list[Block]:
    """Sort items into the audience's groups, order them, and apply the limits per status.

    Args:
        items: Candidate items.
        audience: The audience.
        settings: Newsletter settings.
        as_of: The report's date, ISO.
        updates: Field-level changes, so a business that just opened is
            placed by its previous stage.

    Returns:
        One block per group with items (one untitled block when the audience has no groups).
    """
    updates = updates or Updates()
    ranker = Ranker(settings.ranking, updates.previous)
    if not audience.groups:
        kept, hidden = _limited(_ordered(items, None, audience, ranker), _caps(None, audience, settings))
        return [Block("", kept, hidden)] if kept else []
    placed: dict[int, list[Item]] = {}
    for item in items:
        entry = item.entry
        upcoming = is_upcoming(entry, as_of)
        index = next(
            (n for n, g in enumerate(audience.groups) if g.fits(entry, upcoming) and not _too_old(entry, g, as_of)),
            None,
        )
        if index is not None:
            placed.setdefault(index, []).append(item)
    out = []
    for n, group in enumerate(audience.groups):
        if n in placed:
            caps = _caps(group, audience, settings)
            kept, hidden = _limited(_ordered(placed[n], group, audience, ranker), caps)
            out.append(Block(fill(group.title, days=audience.past_days), kept, hidden))
    return out


BRIEF_SENTENCE_CHARS = 160
"""The report's sentence in an "In 60 seconds" bullet is cut near this length."""


def brief_bullet(
    label: str, item: Item, fields: tuple[str, ...], style: LineStyle, update: str = "", show_status: bool = False
) -> str:
    """One "In 60 seconds" bullet: the label, the business, what changed, its figures, and what it is.

    The status is left off by default, since the bullet sits under a status label.

    Args:
        label: The bullet's topic, such as "Hiring".
        item: The item.
        fields: Figures to show.
        style: How lines are written: its status marks, and when to warn.
        update: What changed, for an updated item.
        show_status: Show the status after the town.

    Returns:
        The bullet, with the report's sentence quoted under it.
    """
    figs = figures(item.entry, fields, 1)[:2]
    parts = [update] if update else []
    if figs:
        text = "; ".join(figs)
        parts.append(upper_first(text) + ".")
    sentence = short_sentence(item.entry, BRIEF_SENTENCE_CHARS)
    sentence = quoted(sentence) + full_entry_link(item, sentence)
    return _with_quote(
        f"- **{label}:** {_head(item, style.marks, show_status)}", parts, sentence, style.warning(item, fields)
    )


def report_gap(previous: Report | None, current: Report, gap_days: int) -> int:
    """Days between the previous report in the archive and this one, when more than `gap_days`, else 0.

    Args:
        previous: The report before it in the archive, or None.
        current: The report.
        gap_days: Gaps longer than this are reported.

    Returns:
        Days, or 0.
    """
    if previous is None:
        return 0
    days = (date.fromisoformat(current.report_date) - date.fromisoformat(previous.report_date)).days
    return days if days > gap_days else 0


def missing_reports_note(since: str, until: str) -> str:
    """Say that reports between two archived ones are missing, so changes may have built up.

    Args:
        since: The earlier report's date, in words.
        until: The later report's date, in words.

    Returns:
        One sentence.
    """
    return say("missing_reports", since=since, until=until)


def counts_sentence(inp: NewsletterInput, updates: Updates, settings: Settings) -> str:
    """Counts of new, updated, and dropped businesses since the last report, with a gap warning.

    Args:
        inp: Newsletter input.
        updates: Field-level changes.
        settings: Newsletter settings, for marks and `gap_days`.

    Returns:
        The sentence.
    """
    c, m = inp.comparison, settings.marks
    since = long_date(inp.previous.report_date) if inp.previous else ""
    tags = {status: m.tag(status) for status in ("new", "updated", "dropped")}
    text = say("counts", since=since, new=len(c.added), updated=len(updates.text), dropped=len(c.removed), tags=tags)
    if report_gap(inp.previous, inp.report, settings.changes.gap_days):
        text += " " + missing_reports_note(since, long_date(inp.report.report_date))
    return text


def table_views_line(views: tuple[TableView, ...], inp: NewsletterInput, settings: Settings) -> list[str]:
    """Links under a section heading to the searchable table, filtered for that section.

    Args:
        views: The section's table views.
        inp: Newsletter input.
        settings: Newsletter settings; only the full report has these links.

    Returns:
        Markdown lines, or none.
    """
    if not settings.full or not views:
        return []
    table = f"../tables/{inp.report.report_id}.html"
    links = [f"[{v.label}]({table}?{urlencode(v.query)})" for v in views]
    # Joined with " · ", not "|", which the website reads as a table.
    return [f"**{settings.table_views_label}** " + " · ".join(links), ""]


def brief_section(inp: NewsletterInput, settings: Settings, updates: Updates) -> list[str]:
    """The "In 60 seconds" part: what changed, then the new and updated businesses, grouped by status.

    Every new business is named. Updated ones follow, biggest change first
    (measured in jobs, so sections compare), up to `brief_items`.
    Each bullet's label names the section the business is listed in:
    "Hiring", "Layoff or closing", "Project". On a first report, with
    nothing to compare, it gives the top item of each section instead.

    Like the sections below it, the bullets sit under "🆕 New" and
    "🔄 Updated" (as bold labels or parent bullets, per `[status_marks]
    style`).

    Args:
        inp: Newsletter input.
        settings: Newsletter settings.
        updates: Field-level changes.

    Returns:
        Markdown lines.
    """
    ranker = Ranker(settings.ranking, updates.previous)
    if inp.comparison.baseline:
        picks = _section_picks(inp, settings, updates, ranker)[: settings.brief_items]
        return [say("brief_heading"), "", *[b for _, b in picks], ""] if picks else []
    changed = _changed_picks(inp, settings, updates)
    new = [p for p in changed if p[0].status == "new"]
    updated = sorted((p for p in changed if p[0].status == "updated"), key=lambda p: ranker.key(p[0], "jobs"))
    picks = [*new, *updated[: settings.brief_items]]
    lines = [say("brief_heading"), "", say("what_changed", counts=counts_sentence(inp, updates, settings))]
    lines += _by_status([(item.status, b) for item, b in picks], settings.marks)
    if updates.wording_only:
        n = len(updates.wording_only)
        lines += ["", say("wording_only", n=n, full=settings.full, report_url=inp.report_url)]
    return [*lines, ""]


def placements(inp: NewsletterInput, settings: Settings, updates: Updates) -> dict[str, tuple[Item, Audience]]:
    """The section each business is listed in, as the sections place them, with no limits.

    Each business goes in the first section the layout places it in, as
    the sections do. A business no section takes is left out.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings; the layout's order and each section's rules.
        updates: Field-level changes.

    Returns:
        Each placed business's item and section, by entry key, in layout order.
    """
    from cbw.newsletter.config import full_report_settings  # every item, as the full report lists them

    full = full_report_settings(settings)
    by_id = {a.id: a for a in full.audiences}
    placed: dict[str, tuple[Item, Audience]] = {}
    for audience in (by_id[n] for n in full.order if n in by_id):
        items = [i for i in candidates(inp, audience, full, updates) if i.entry.key not in placed]
        for block in blocks(items, audience, full, inp.report.report_date, updates):
            placed.update((i.entry.key, (i, audience)) for i in block.items)
    return placed


def _changed_picks(inp: NewsletterInput, settings: Settings, updates: Updates) -> list[tuple[Item, str]]:
    """Every new and updated business, with its "In 60 seconds" bullet, in layout order.

    A business no section takes is labeled "Other news", as the part that lists it.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings.
        updates: Field-level changes.

    Returns:
        (item, bullet) pairs.
    """
    placed = placements(inp, settings, updates)
    style = line_style(inp, settings, updates)
    picks: list[tuple[Item, str]] = []
    for item, audience in placed.values():
        if item.status in ("new", "updated"):
            label = audience.brief_label or audience.title
            picks.append(
                (item, brief_bullet(label, item, audience.fields, style, updates.text.get(item.entry.key, "")))
            )
    for e in inp.report.entries:
        status = entry_status(e, inp.comparison)
        if e.key not in placed and status in ("new", "updated"):
            item = Item(e, status, inp.tracks.get(e.key), inp.profile_url(e.key))
            picks.append(
                (
                    item,
                    brief_bullet(say("other_label"), item, OTHER_FIELDS, style, updates.text.get(e.key, "")),
                )
            )
    return picks


def _section_picks(
    inp: NewsletterInput, settings: Settings, updates: Updates, ranker: Ranker
) -> list[tuple[Item, str]]:
    """The top item of each section for a first report's "In 60 seconds", each business once, with its bullet.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings.
        updates: Field-level changes.
        ranker: Orders items by importance.

    Returns:
        (item, bullet) pairs, in section order.
    """
    style = line_style(inp, settings, updates)
    picks: list[tuple[Item, str]] = []
    used: set[str] = set()
    for audience in settings.audiences:
        found = blocks(
            candidates(inp, audience, settings, updates), audience, settings, inp.report.report_date, updates
        )
        choices = [i for i in found[0].items if i.entry.key not in used] if found else []
        if choices:
            top = min(choices, key=lambda i: ranker.key(i, audience.rank_by))
            used.add(top.entry.key)
            label = audience.brief_label or audience.title
            picks.append((top, brief_bullet(label, top, audience.fields, style, "", True)))
    return picks


def _by_status(picks: list[tuple[str, str]], marks: StatusMarks) -> list[str]:
    """Bullets under status labels, or nested under status bullets, in the order new, updated, listed.

    Args:
        picks: (status, bullet) pairs.
        marks: Status marks; `marks.style` picks labels or bullets.

    Returns:
        Markdown lines.
    """
    lines: list[str] = []
    for status in ("new", "updated", "listed"):
        group = [b for st, b in picks if st == status]
        if not group:
            continue
        if marks.style == "bullets":
            lines.append(f"- **{marks.tag(status)}**")
            lines += ["  " + x if x else x for b in group for x in b.split("\n")]
        else:
            lines += ["", f"**{marks.tag(status)}**", "", *group]
    return lines


def _successor(inp: NewsletterInput, gone: Entry) -> str:
    """A current entry that mentions a dropped business by name, such as a buyer of its plant.

    Args:
        inp: Newsletter input.
        gone: The dropped entry.

    Returns:
        The current business's name, or "".
    """
    names = {gone.business, display_name(gone.business), gone.name_as_printed or ""} - {""}
    patterns = [re.compile(rf"\b{re.escape(n)}\b", re.IGNORECASE) for n in names]
    for e in inp.report.entries:
        if e.key != gone.key and any(p.search(e.text) for p in patterns):
            return display_name(e.business)
    return ""


def _dropped_line(inp: NewsletterInput, e: Entry, pending: bool) -> str:
    """One business that left the report.

    Args:
        inp: Newsletter input.
        e: The dropped entry, from the previous report.
        pending: True when it was last listed as not yet done.

    Returns:
        A Markdown list line.
    """
    due = e.expected_when if pending else ""
    text = say("dropped", stage=stage_label(e.stage).lower(), due=due, successor=_successor(inp, e))
    return f"- {name_and_place(e, inp.profile_url(e.key, previous=True))}: {text}"


def dropped_section(inp: NewsletterInput, settings: Settings) -> list[str]:
    """The "Off the list" part: businesses the previous report listed and this one doesn't.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings.

    Returns:
        Markdown lines, or none on a first report or when nothing left.
    """
    if inp.previous is None or inp.comparison.baseline:
        return []
    before = inp.previous.by_key()
    gone = [before[k] for k in inp.comparison.removed if k in before]
    return _dropped_lines(inp, settings, gone)


def line_style(inp: NewsletterInput, settings: Settings, updates: Updates) -> LineStyle:
    """How this draft writes its lines: the newsletter's way, or the full report's.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings; `settings.full` picks the full report's way.
        updates: Field-level changes.

    Returns:
        The line style.
    """
    p = settings.promises
    return LineStyle(inp.report.report_date, settings.marks, updates, settings.full, p.grace_days, p.stale_days)


OTHER_FIELDS = ("wage", "jobs_new", "jobs_existing", "jobs_lost", "warn", "money", "reason", "expected")
"""What a line in "Other news" shows: any figure, since its entries fit no one section."""


def rest_section(inp: NewsletterInput, settings: Settings, updates: Updates, listed: set[str]) -> list[str]:
    """The "Other news" part: current entries no section takes, and none of the parts above showed.

    New and updated entries are always current. An unchanged one is left
    out when it is old news (see `is_recent`); the searchable table still
    lists it. The newsletter keeps to its limits, with "And N more".

    Args:
        inp: Newsletter input.
        settings: Newsletter settings.
        updates: Field-level changes.
        listed: Keys already shown; updated in place.

    Returns:
        Markdown lines, or none when every current entry was shown.
    """
    year = int(inp.report.report_date[:4])
    placed = placements(inp, settings, updates)  # a section takes these, even when its limits cut them here
    items = [
        Item(e, entry_status(e, inp.comparison), inp.tracks.get(e.key), inp.profile_url(e.key))
        for e in inp.report.entries
        if e.key not in listed and e.key not in placed
    ]
    items = [
        i for i in items if i.status != "listed" or is_recent(i.entry, year, settings.charts.recent_years, i.since)
    ]
    if not items:
        return []
    items.sort(key=lambda i: (STATUS_ORDER[i.status], i.since_order))
    caps = {"new": settings.max_new, "updated": settings.max_updated, "listed": settings.max_listed}
    kept, hidden = _limited(items, caps)
    style = line_style(inp, settings, updates)
    lines = [say("rest_heading"), "", say("rest_intro"), ""]
    lines += status_lines(kept, OTHER_FIELDS, style, not inp.comparison.baseline)
    lines += ["", *more_line(hidden, inp.report_url)] if hidden else []
    listed.update(i.entry.key for i in kept)
    return [*lines, ""]


def _dropped_names(inp: NewsletterInput, gone: list[Entry]) -> str:
    """Dropped businesses as one line of linked names and towns.

    Args:
        inp: Newsletter input, for links to business pages.
        gone: Entries from the previous report.

    Returns:
        The names, comma-separated.
    """
    return _names([Item(e, "listed", url=inp.profile_url(e.key, previous=True)) for e in gone])


def _dropped_lines(inp: NewsletterInput, settings: Settings, gone: list[Entry]) -> list[str]:
    """Businesses that left the report: never confirmed first, then the rest.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings.
        gone: Entries from the previous report that left.

    Returns:
        Markdown lines, or none when nothing left.
    """
    if not gone:
        return []
    cfg = settings.changes
    lines = [f"## {settings.marks.tag('dropped')}", ""]
    for title, pending in ((say("never_confirmed"), True), (say("happened"), False)):
        group = [e for e in gone if is_pending(e) == pending]
        if group and not pending and not settings.full:
            # What happened is old news: the newsletter names these; the full report gives each a line.
            names = _dropped_names(inp, group[: cfg.max_dropped])
            hidden = len(group) - cfg.max_dropped
            lines += [say("dropped_names", title=title, names=names, hidden=hidden, url=inp.report_url), ""]
        elif group:
            note = say("dropped_note") if pending else ""
            after_folds = settings.full and not pending and any(is_pending(e) for e in gone)
            # A fold has no space under it on the website, so a title right after folds gets its own.
            heading = f'<p style="margin-top: 1em"><strong>{title}</strong></p>' if after_folds else f"**{title}**"
            lines += [heading, "", *([note, ""] if note else [])]
            for e in group[: cfg.max_dropped]:
                text = _dropped_line(inp, e, pending)
                # The full report's line opens to the entry's last paragraph, anchored for links.
                summary = anchor_span(e) + text.removeprefix("- ")
                lines.append(fold(summary, [f"> {quoted(readable_text(e.text, e))}"]) if settings.full else text)
            lines += more_line(len(group) - cfg.max_dropped, inp.report_url)
            lines.append("")
    return lines
