"""Find dates in entry text and flag promises whose date has passed."""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from typing import TYPE_CHECKING

from cbw.models import DateMention

if TYPE_CHECKING:
    from collections.abc import Iterator

MONTHS = {name.lower(): number for number, name in enumerate(calendar.month_name) if name}
"""Month name (lower case) to month number."""

SEASON_ENDS = {"spring": (6, 20), "summer": (9, 22), "fall": (12, 20), "autumn": (12, 20), "winter": (3, 20)}
SEASON_STARTS = {"spring": (3, 20), "summer": (6, 21), "fall": (9, 22), "autumn": (9, 22), "winter": (12, 21)}
"""Last (month, day) of each season; winter ends in the following year."""

FUTURE_CUES = re.compile(
    r"\b(will|plans? to|plans? on|planning to|is planning|expects? to|is expected to|slated to|"
    r"should|could|would|hopes to|targeted for|is closing|is looking to|by the end of)\b",
    re.IGNORECASE,
)
"""Wording that promises something in the future."""

REPORTED_SPEECH = re.compile(r"\b(was reported|was announced|had been|were reported)\b", re.IGNORECASE)
"""Sentences that recount old news, whose future tense is not a promise."""

LEADING_DATE = re.compile(r"(?:(?:by|in|on|starting|beginning)\s+)?", re.IGNORECASE)
"""Words that may come before a date that opens a sentence ("By June 2027, ...")."""

DATE_PATTERN = re.compile(
    r"\b(?:(?P<month>" + "|".join(MONTHS) + r")\s+(?:(?P<day>\d{1,2}),\s+)?(?P<month_year>20\d\d)"
    r"|(?:(?:early|mid|late|the end of|end of)[\s-]+)?(?P<season>spring|summer|fall|autumn|winter)\s+"
    r"(?P<season_year>20\d\d)"
    r"|(?:(?:by|in|before|until)\s+(?:the end of\s+)?(?:mid-)?)(?P<year>20\d\d)\b)",
    re.IGNORECASE,
)
"""Dates like "June 22, 2026", "March 2025", "spring 2027", "by 2025"."""

_ANY_DATE = re.sub(r"\(\?P<\w+>", "(?:", DATE_PATTERN.pattern)
RANGE_PATTERN = re.compile(
    rf"\bbetween\s+(?:{_ANY_DATE})\s+and\s+(?:{_ANY_DATE})"
    r"|\bbetween\s+(?P<month>"
    + "|".join(MONTHS)
    + r")\s+(?P<day1>\d{1,2})\s+and\s+(?P<day2>\d{1,2}),\s+(?P<year>20\d\d)",
    re.IGNORECASE,
)
"""One span of time: "between March 31, 2027 and April 14, 2027", "between March 9 and 23, 2025"."""

_SENTENCE_BREAK = re.compile(r"(?<=[a-z0-9)][.!?])\s+(?=[A-Z])")


def period_end(match: re.Match[str]) -> date | None:
    """Return the last day of the period a `DATE_PATTERN` match names.

    "March 2025" ends on March 31, 2025; "spring 2027" on June 20, 2027;
    "by 2025" on December 31, 2025. A full date ends on itself.

    Args:
        match: A match from `DATE_PATTERN`.

    Returns:
        The end date, or None if the match is not a valid date.
    """
    try:
        if match.group("month_year"):
            year = int(match.group("month_year"))
            month = MONTHS[match.group("month").lower()]
            day = int(match.group("day")) if match.group("day") else calendar.monthrange(year, month)[1]
            return date(year, month, day)
        if match.group("season_year"):
            year = int(match.group("season_year"))
            season = match.group("season").lower()
            month, day = SEASON_ENDS[season]
            return date(year + (1 if season == "winter" else 0), month, day)
        if match.group("year"):
            return date(int(match.group("year")), 12, 31)
    except ValueError:
        return None
    return None


def range_bounds(when: str) -> tuple[str, str] | None:
    """The first and last day of a span such as "between March 9 and 23, 2025".

    Args:
        when: A date as printed.

    Returns:
        (start, end), ISO, or None when `when` is not a span.

    Examples:
        >>> range_bounds("between March 9 and 23, 2025")
        ('2025-03-09', '2025-03-23')
        >>> range_bounds("between March 31, 2027 and April 14, 2027")
        ('2027-03-31', '2027-04-14')
        >>> range_bounds("March 31, 2027") is None
        True
    """
    span = RANGE_PATTERN.fullmatch(when)
    if not span:
        return None
    try:
        if span.group("month"):
            year, month = int(span.group("year")), MONTHS[span.group("month").lower()]
            return date(year, month, int(span.group("day1"))).isoformat(), date(
                year, month, int(span.group("day2"))
            ).isoformat()
        first, last = DATE_PATTERN.finditer(when)
    except ValueError:
        return None
    first_end, last_end = period_end(first), period_end(last)
    if not first_end or not last_end:
        return None
    return earliest_date(first.group(0), first_end.isoformat()), last_end.isoformat()


def earliest_date(when: str, end: str) -> str:
    """The first day a promised period could arrive, for "is it coming up soon?".

    A promise is stored by the end of its period, so "spring 2027" is not
    called late before June 20. To ask whether it may happen soon, its
    start counts instead.

    Args:
        when: The promise as written, such as "spring 2027" or "March 2027".
        end: Its stored end date, ISO.

    Returns:
        The ISO start date of the season or month, or `end` for anything else.

    Examples:
        >>> earliest_date("spring 2027", "2027-06-20")
        '2027-03-20'
        >>> earliest_date("winter 2027", "2028-03-20")
        '2027-12-21'
        >>> earliest_date("March 2027", "2027-03-31")
        '2027-03-01'
        >>> earliest_date("by the end of 2026", "2026-12-31")
        '2026-12-31'
    """
    span = range_bounds(when)
    if span:
        return span[0]
    match = DATE_PATTERN.search(when)
    if not match or not end:
        return end
    if match.group("season_year"):
        month, day = SEASON_STARTS[match.group("season").lower()]
        return date(int(match.group("season_year")), month, day).isoformat()
    if match.group("month_year") and not match.group("day"):
        return end[:8] + "01"
    return end


def split_sentences(text: str) -> list[str]:
    """Split text into sentences without breaking on initials like "M.".

    Args:
        text: Entry text.

    Returns:
        Sentences in order.
    """
    return [s.strip() for s in _SENTENCE_BREAK.split(text) if s.strip()]


def is_stale(sentence: str, as_of: date) -> bool:
    """Check whether a sentence promises something by a date already past.

    The sentence must promise a date (see `is_promise`) that has passed.

    Args:
        sentence: One sentence.
        as_of: The report's update date.

    Returns:
        True if the promise is overdue.

    Examples:
        >>> is_stale("The bank will open four branches by 2025.", date(2026, 11, 23))
        True
    """
    return any(m.kind == "promise" and m.date < as_of.isoformat() for m in date_mentions(sentence))


_YEAR_ONLY = re.compile(r"\b(19[89]\d|20\d\d)\b")


def event_date(text: str) -> tuple[str, str]:
    """Find the first month-and-year date in an entry, past or future.

    Used to place layoffs and projects on a timeline. "June 22, 2026" gives
    that day; "October 2026" gives the last day of October.

    Args:
        text: Entry text.

    Returns:
        The ISO date and the date as printed, or ("", "") if none.

    Examples:
        >>> event_date("FULTON THERMAL CORP. laid off 32 workers on May 8, 2025, due to recent tariffs.")
        ('2025-05-08', 'May 8, 2025')
    """
    for match in DATE_PATTERN.finditer(text):
        if match.group("month_year"):
            end = period_end(match)
            if end:
                return end.isoformat(), match.group(0)
    return "", ""


def latest_year(text: str) -> int | None:
    """The most recent year an entry mentions, to spot old news still carried.

    Args:
        text: Entry text.

    Returns:
        The latest year from 1980 on, or None if no year is mentioned.

    Examples:
        >>> latest_year("As of September 22, 2022, 1,000 workers had been hired by Thanksgiving 2022.")
        2022
    """
    years = [int(y) for y in _YEAR_ONLY.findall(text)]
    return max(years) if years else None


def promised_date(text: str, as_of: date | None = None) -> tuple[str, str]:
    """Find the next date an entry promises something by.

    Uses the same rules as `is_stale`: future wording, then a date after it,
    outside reported speech. An entry often gives several milestones
    ("construction should begin in March 2025 and be completed by November
    2026"). The next one still ahead of `as_of` is the date to watch. If all
    have passed, the missed promise is the last one in the entry's first
    sentence, which names what the entry is about ("will open a primary
    care clinic on March 2, 2026"); a later sentence's date is often for
    something added on ("In Summer 2026, the facility plans to add ...").
    With no promise in the first sentence, it is the last one. Without
    `as_of`, the first promise is returned.

    Args:
        text: Entry text.
        as_of: The report's update date, or None.

    Returns:
        The period's last day as an ISO date and the date as printed, or
        ("", "") if no promise is found.

    Examples:
        >>> promised_date("Work began in 2024. The store will open in spring 2027.")
        ('2027-06-20', 'spring 2027')
        >>> text = "Construction should begin in March 2025 and be completed by November 2026."
        >>> promised_date(text, date(2026, 11, 23))
        ('2026-11-30', 'November 2026')
        >>> promised_date(text, date(2027, 1, 1))
        ('2026-11-30', 'November 2026')
        >>> clinic = "The clinic will open on March 2, 2026. In summer 2026, it plans to add specialty hours."
        >>> promised_date(clinic, date(2026, 12, 14))
        ('2026-03-02', 'March 2, 2026')
    """
    found = [m for m in date_mentions(text) if m.kind == "promise"]
    if not found:
        return "", ""
    if as_of is None:
        return found[0].date, found[0].when
    ahead = [m for m in found if m.date >= as_of.isoformat()]
    if ahead:
        return ahead[0].date, ahead[0].when
    first = split_sentences(text)[0]
    missed = ([m for m in found if m.sentence == first] or found)[-1]
    return missed.date, missed.when


def promises(text: str) -> Iterator[tuple[str, str]]:
    """Every date an entry promises something by, in the order written.

    Args:
        text: Entry text.

    Yields:
        tuple[str, str]: The period's last day as an ISO date, and the date as printed.
    """
    for mention in date_mentions(text):
        if mention.kind == "promise":
            yield mention.date, mention.when


def date_mentions(text: str) -> list[DateMention]:
    """Every date in an entry, in the order written, each marked as a promise or not.

    A date is a promise by the rules of `is_promise`.

    Args:
        text: Entry text.

    Returns:
        The dates.

    Examples:
        >>> found = date_mentions("Work began in March 2025. It will open in spring 2027.")
        >>> [(m.kind, m.when, m.date, m.start) for m in found]
        [('stated', 'March 2025', '2025-03-31', '2025-03-01'), ('promise', 'spring 2027', '2027-06-20', '2027-03-20')]
    """
    found = []
    for sentence in split_sentences(text):
        for match in _dates_in(sentence):
            end = _last_day(match)
            if end:
                kind = "promise" if is_promise(sentence, match) else "stated"
                when = match.group(0)
                found.append(DateMention(kind, when, end, earliest_date(when, end), sentence))
    return found


def _last_day(match: re.Match[str]) -> str:
    """The last day a date or span from `_dates_in` covers.

    Args:
        match: A `RANGE_PATTERN` or `DATE_PATTERN` match.

    Returns:
        The day, ISO, or "" when it is not a real date.
    """
    span = range_bounds(match.group(0))
    if span:
        return span[1]
    end = period_end(match) if match.re is DATE_PATTERN else None
    return end.isoformat() if end else ""


def _dates_in(sentence: str) -> list[re.Match[str]]:
    """A sentence's dates in order, a span ("between March 9 and 23, 2025") as one.

    Args:
        sentence: One sentence.

    Returns:
        `RANGE_PATTERN` and `DATE_PATTERN` matches, none inside another.
    """
    spans = list(RANGE_PATTERN.finditer(sentence))
    inside = [m for m in DATE_PATTERN.finditer(sentence) if not any(r.start() <= m.start() < r.end() for r in spans)]
    return sorted([*spans, *inside], key=lambda m: m.start())


def is_promise(sentence: str, match: re.Match[str]) -> bool:
    """Whether a sentence promises something by the date it names at `match`.

    Future wording ("will", "plans to", "would") must come before the date,
    or the date must open the sentence and the future wording follow in the
    same clause ("By June 2027, about 3,000 workers will be on site").
    Reported speech ("It was reported ... will hire") promises nothing.

    Args:
        sentence: One sentence.
        match: A `DATE_PATTERN` match in it.

    Returns:
        True for a promise.

    Examples:
        >>> def check(sentence):
        ...     return [is_promise(sentence, m) for m in DATE_PATTERN.finditer(sentence)]
        >>> check("The last facility would be completed in 2041.")
        [True]
        >>> check("By June 2027, about 3,000 construction workers will be on site.")
        [True]
        >>> check("In 2025, Micron hired Gilbane Co., and they will hire subcontractors.")
        [False]
        >>> check("Employment stood at 350 in 2021 and will reach 550 by the end of 2024.")
        [False, True]
    """
    if REPORTED_SPEECH.search(sentence):
        return False
    cue = FUTURE_CUES.search(sentence)
    if not cue:
        return False
    if match.start() >= cue.start():
        return True
    opens = LEADING_DATE.fullmatch(sentence[: match.start()]) is not None
    rest = sentence[match.end() : cue.start()]
    return opens and rest.startswith(",") and " and " not in rest


def stale_sentences(text: str, as_of: date) -> list[str]:
    """List an entry's sentences that promise a date already past.

    Args:
        text: Entry text.
        as_of: The report's update date.

    Returns:
        Overdue sentences in order.
    """
    return [s for s in split_sentences(text) if is_stale(s, as_of)]


OVERDUE_GRACE_DAYS = 14
"""Days after a promised date before it counts as passed with no news (`[promises] grace_days`)."""


def is_overdue(due: str | None, as_of: str, grace_days: int = OVERDUE_GRACE_DAYS) -> bool:
    """Whether a promised date passed more than `grace_days` before the report.

    A date a few days before the report is usually just news the report
    has not caught up with yet, not a broken promise.

    Args:
        due: The promised date, ISO, or None.
        as_of: The report's date, ISO.
        grace_days: Days of grace after the promised date.

    Returns:
        True when the date is that far past.

    Examples:
        >>> is_overdue("2026-11-18", "2026-11-23"), is_overdue("2026-10-01", "2026-11-23")
        (False, True)
    """
    if not due:
        return False
    return due < (date.fromisoformat(as_of) - timedelta(days=grace_days)).isoformat()
