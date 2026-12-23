"""Render the site's pages from the Jinja templates in `templates/`.

The wording and layout of each page live in `templates/`, so they can be
edited without touching Python. Python works out the facts (counts, dates,
links, rows) and hands them to a template by name.

Templates ending in `.html` or `.xml` escape every value they are given
unless it is marked safe, so text from DOL's report can't break a page.
Markdown templates (`.md`) don't escape: Jekyll turns them into HTML.
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, nodes, select_autoescape
from markupsafe import Markup

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
"""The folder holding every page template."""


def _blank_if_none(value: Any) -> Any:
    """Print a missing data value, stored as None, as nothing rather than "None".

    Args:
        value: A value a template prints.

    Returns:
        "" for None, else the value.
    """
    return "" if value is None else value


_ENV = Environment(
    finalize=_blank_if_none,
    loader=FileSystemLoader(TEMPLATES),
    autoescape=select_autoescape(["html", "xml"]),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=True,
)
"""One environment for every template. An undefined name is an error, not a blank; a None value prints as nothing."""

LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
"""A Markdown link to a web address: "[words](https://...)"."""


def markdown_links(text: str) -> Markup:
    """Escape text and turn its Markdown links into HTML links.

    Templates use it as the `markdown_links` filter, so words typed into an
    HTML template can carry links written the Markdown way.

    Args:
        text: Plain text with "[words](https://...)" links.

    Returns:
        HTML.

    Examples:
        >>> str(markdown_links("Hi & [book a time](https://cal.com/x)."))
        'Hi &amp; <a href="https://cal.com/x">book a time</a>.'
    """
    escaped = html.escape(str(text), quote=False)
    return Markup(LINK.sub(lambda m: f'<a href="{html.escape(m.group(2))}">{m.group(1)}</a>', escaped))


_ENV.filters["markdown_links"] = markdown_links


def render(template: str, /, **context: Any) -> str:
    """Fill in a template.

    Args:
        template: The template's path under `templates/`, such as "home.md".
        **context: The values the template uses.

    Returns:
        The filled-in text.
    """
    return _ENV.get_template(template).render(**context)


def macro(template: str, name: str, /, **values: Any) -> str:
    """Fill in one macro from a template, such as one fixed sentence.

    Args:
        template: The template's path under `templates/`.
        name: The macro's name.
        **values: The macro's arguments.

    Returns:
        The filled-in text.
    """
    return str(getattr(_ENV.get_template(template).module, name)(**values))


def say(name: str, /, **values: Any) -> str:
    """One of the newsletter's fixed sentences or headings, from `templates/newsletter/sentences.md`.

    Args:
        name: The sentence's macro name, such as "more_line".
        **values: The values it uses.

    Returns:
        The sentence.
    """
    return macro("newsletter/sentences.md", name, **values)


def raw(name: str) -> str:
    """A template file's text as it is, without filling anything in.

    For files written in another template language, such as the Jekyll
    page layout, which Jekyll fills in when it builds the site.

    Args:
        name: The file's path under `templates/`.

    Returns:
        The file's text.
    """
    return (TEMPLATES / name).read_text(encoding="utf-8")


def parts(template: str, function: str = "part") -> tuple[str, ...]:
    """The names a template passes to one function, in the order they appear.

    The newsletter's layout places each part the code builds with a line
    like `{{ part("brief") }}`. Reading the names without filling the
    template in tells the code which parts there are, and in what order,
    before it builds them.

    Args:
        template: The template's path under `templates/`.
        function: The function's name in the template.

    Returns:
        Each name given as the function's first argument, in order.
    """
    source = (TEMPLATES / template).read_text(encoding="utf-8")
    calls = _ENV.parse(source).find_all(nodes.Call)
    return tuple(
        str(call.args[0].value)
        for call in calls
        if isinstance(call.node, nodes.Name)
        and call.node.name == function
        and call.args
        and isinstance(call.args[0], nodes.Const)
    )
