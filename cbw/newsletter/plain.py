"""Plain-English lines built from settings and data alone, with no AI."""

from __future__ import annotations

from typing import TYPE_CHECKING

from cbw.templates import say

if TYPE_CHECKING:
    from cbw.newsletter.config import Audience


def section_lead(audience: Audience) -> str:
    """The italic line saying who a section is most useful for.

    Args:
        audience: The section.

    Returns:
        Markdown, or "".
    """
    return say("section_lead", useful_for=audience.useful_for) if audience.useful_for else ""
