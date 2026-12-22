"""Render the site's pages from the Jinja templates in `templates/`.

The wording and layout of each page live in `templates/`, so they can be
edited without touching Python. Python works out the facts (counts, dates,
links, rows) and hands them to a template by name.

Templates ending in `.html` or `.xml` escape every value they are given
unless it is marked safe, so text from DOL's report can't break a page.
Markdown templates (`.md`) don't escape: Jekyll turns them into HTML.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
"""The folder holding every page template."""

_ENV = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=select_autoescape(["html", "xml"]),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=True,
)
"""One environment for every template. A missing value is an error, not a blank."""


def render(template: str, **context: Any) -> str:
    """Fill in a template.

    Args:
        template: The template's path under `templates/`, such as "home.md".
        **context: The values the template uses.

    Returns:
        The filled-in text.
    """
    return _ENV.get_template(template).render(**context)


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
