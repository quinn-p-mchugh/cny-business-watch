"""Newsletter parts beyond the audience sections: job fairs and events, and coming up."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import TYPE_CHECKING

from cbw.changes import DONE_STAGES
from cbw.dates import DATE_PATTERN, earliest_date, is_overdue, period_end, split_sentences
from cbw.events import is_event, stage_label
from cbw.models import Entry
from cbw.newsletter.select import entry_status
from cbw.newsletter.writer import fill
from cbw.prose import bold_name, display_name, long_date, name_and_place, readable_text
from cbw.templates import say

if TYPE_CHECKING:
    from cbw.newsletter.config import Settings
    from cbw.newsletter.render import NewsletterInput


def promises_section(inp: NewsletterInput, settings: Settings) -> list[str]:
    """What is expected soon, and promised dates that have passed, in sentences.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings.

    Returns:
        Markdown lines, or none if there is nothing to list.
    """
    p = settings.promises
    if not p.enabled:
        return []
    today = date.fromisoformat(inp.edition.edition_date)
    horizon = (today + timedelta(days=p.upcoming_days)).isoformat()
    dated = [e for e in inp.edition.entries if e.expected_date]
    upcoming = sorted(
        (
            e
            for e in dated
            if today.isoformat() <= e.expected_date and earliest_date(e.expected_when, e.expected_date) <= horizon
        ),
        key=lambda e: e.expected_date,
    )
    overdue = sorted(
        (e for e in dated if is_overdue(e.expected_date, today.isoformat(), p.grace_days)),
        key=lambda e: e.expected_date,
    )
    overdue = overdue if p.max_overdue else []
    if not upcoming and not overdue:
        return []
    lines = [say("coming_up"), ""]
    if upcoming:
        lines += [say("upcoming_intro", months=p.upcoming_days // 30), ""]
        lines += [
            say(
                "upcoming",
                when=e.expected_when,
                who=name_and_place(e, inp.profile_url(e.key)),
                mark=(future_mark(e.stage) or "expected").lower(),
            )
            for e in upcoming[: p.max_upcoming]
        ]
        lines += more_line(len(upcoming) - p.max_upcoming, inp.report_url)
        lines.append("")
    if overdue:
        lines += [say("overdue_intro"), ""]
        lines += [
            say(
                "overdue",
                who=name_and_place(e, inp.profile_url(e.key)),
                when=e.expected_when,
                since=_listed_for(inp, e),
            )
            for e in overdue[: p.max_overdue]
        ]
        lines += more_line(len(overdue) - p.max_overdue, inp.report_url)
        lines.append("")
    return lines


UPCOMING_WORDS = {"closed": "Closing", "laid_off": "Layoffs"}
"""What a future date marks on an entry whose stage says it already closed or laid people off."""


def future_mark(stage: str) -> str:
    """What a date still ahead marks on an entry at a stage, in a word or two.

    A future date on an entry whose stage says it already happened
    ("opened", but "spring 2027") is a promise about something else, such
    as reaching a staff count or a second location, so it reads "Expected"
    rather than "Opened". A future date on a closing or layoff still says
    which ("Layoffs", "Closing").

    Args:
        stage: The entry's stage.

    Returns:
        The words, or "" when there is no stage.

    Examples:
        >>> future_mark("opened")
        'Expected'
        >>> future_mark("planned")
        'Planned'
    """
    if stage in DONE_STAGES:
        return UPCOMING_WORDS.get(stage, "Expected")
    return stage_label(stage)


def more_line(hidden: int, report_url: str) -> list[str]:
    """A line saying how many more items the full report has, when a list was cut.

    Args:
        hidden: How many were cut.
        report_url: The full report's address.

    Returns:
        A one-line list, or an empty list when nothing was cut.
    """
    return [say("more_line", hidden=hidden, url=report_url)] if hidden > 0 else []


def _listed_for(inp: NewsletterInput, entry: Entry) -> str:
    """How long the archive has listed an entry, when it is more than one edition.

    Args:
        inp: Newsletter input, for business histories.
        entry: An entry.

    Returns:
        The first report's date, such as "May 1, 2025", or "".
    """
    track = inp.tracks.get(entry.key)
    if track and len(track.appearances) > 1:
        return long_date(track.first_seen[:10])
    return ""


@dataclass(frozen=True)
class Event:
    """A job fair, hearing, or other dated event an entry mentions.

    Attributes:
        entry: The entry it comes from.
        when: The date as printed, or "".
        iso: The date, ISO, or "".
        text: The event's sentences, made readable.
    """

    entry: Entry
    when: str
    iso: str
    text: str


def find_events(entries: list[Entry], keywords: tuple[str, ...] = ()) -> list[Event]:
    """Find sentences about events, such as "will hold a job fair ... on October 21, 2026".

    A matching sentence with no date of its own ("The job fair was held at
    ...") is added to the entry's event before it.

    Args:
        entries: Report entries.
        keywords: Phrases that mark an event, case ignored; by default
            `[events] keywords` in `config/events.toml`, the parser's own.

    Returns:
        Events in report order.
    """
    events: list[Event] = []
    for entry in entries:
        last: Event | None = None
        for sentence in split_sentences(entry.text):
            if not is_event(sentence, keywords):
                last = None
                continue
            match = next((m for m in DATE_PATTERN.finditer(sentence) if m.group("month_year")), None)
            end = period_end(match) if match else None
            text = readable_text(sentence, entry)
            if not end and last is not None:
                last = Event(entry, last.when, last.iso, f"{last.text} {text}")
                events[-1] = last
                continue
            last = Event(entry, match.group(0) if match and end else "", end.isoformat() if end else "", text)
            events.append(last)
    return events


def _event_line(event: Event, held: bool) -> str:
    """One event: the date first, then what and where.

    Args:
        event: The event.
        held: Whether it was already held.

    Returns:
        A Markdown list line.
    """
    name = display_name(event.entry.business)
    named = name in event.text
    text = bold_name(event.text, event.entry) if named else event.text
    return say("event", text=text, name="" if named else name, when=event.when, held=held)


def events_section(inp: NewsletterInput, settings: Settings) -> list[str]:
    """Job fairs, hearings, and other dated events: upcoming first, then recently held.

    Events held more than `past_days` before the report are left out.
    Undated ones are kept only if the entry is new or updated since the
    last report.

    Args:
        inp: Newsletter input.
        settings: Newsletter settings.

    Returns:
        Markdown lines, or none if there are no events to list.
    """
    cfg = settings.events
    if not cfg.enabled:
        return []
    as_of = inp.edition.edition_date
    cutoff = (date.fromisoformat(as_of) - timedelta(days=cfg.past_days)).isoformat()
    entries = [e for e in inp.edition.entries if not settings.counties or e.county in settings.counties]
    events = find_events(entries)
    upcoming = sorted((e for e in events if e.iso >= as_of), key=lambda e: e.iso)
    held = sorted((e for e in events if cutoff <= e.iso < as_of), key=lambda e: e.iso, reverse=True)
    undated = [e for e in events if not e.iso and entry_status(e.entry, inp.comparison) in ("new", "updated")]
    chosen = (upcoming + undated + held)[: cfg.max_items]
    if not chosen:
        return []
    lines = [f"## {cfg.title}", ""]
    if cfg.note:
        lines += [fill(cfg.note, days=cfg.past_days), ""]
    lines += [_event_line(e, e in held) for e in chosen]
    return [*lines, ""]
