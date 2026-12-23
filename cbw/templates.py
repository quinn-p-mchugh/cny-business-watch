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
from collections.abc import Iterator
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


def parts(template: str, function: str = "part", **flags: bool) -> tuple[str, ...]:
    """The names a template passes to one function, in the order they appear.

    The newsletter's layout places each part the code builds with a line
    like `{{ part("brief") }}`. Reading the names without filling the
    template in tells the code which parts there are, and in what order,
    before it builds them.

    Args:
        template: The template's path under `templates/`.
        function: The function's name in the template.
        **flags: Values the template tests, such as `full=True`. A part inside
            `{% if full %}` or `{% if not full %}` is kept only when the test
            passes. With no flags, every part is read.

    Returns:
        Each name given as the function's first argument, in order.
    """
    source = (TEMPLATES / template).read_text(encoding="utf-8")
    return tuple(_names(_ENV.parse(source), function, flags))


def _names(node: nodes.Node, function: str, flags: dict[str, bool]) -> Iterator[str]:
    """The names passed to `function` under one node, skipping branches the flags rule out; see `parts`.

    Args:
        node: A node of the parsed template.
        function: The function's name in the template.
        flags: Values the template tests.

    Yields:
        str: Each name, in the order it appears.
    """
    passed = _test(node.test, flags) if isinstance(node, nodes.If) else None
    if isinstance(node, nodes.If) and passed is not None:
        for child in node.body if passed else [*node.elif_, *node.else_]:
            yield from _names(child, function, flags)
        return
    if isinstance(node, nodes.Call) and isinstance(node.node, nodes.Name) and node.node.name == function:
        first = node.args[0] if node.args else None
        if isinstance(first, nodes.Const):
            yield str(first.value)
    for child in node.iter_child_nodes():
        yield from _names(child, function, flags)


def _test(test: nodes.Node, flags: dict[str, bool]) -> bool | None:
    """Whether an `{% if %}` test passes, when it tests one flag or its opposite.

    Args:
        test: The test.
        flags: Values the template tests.

    Returns:
        True or False, or None for a test that isn't `name` or `not name` for a known flag.
    """
    if isinstance(test, nodes.Name) and test.name in flags:
        return flags[test.name]
    if isinstance(test, nodes.Not):
        inner = _test(test.node, flags)
        return None if inner is None else not inner
    return None
