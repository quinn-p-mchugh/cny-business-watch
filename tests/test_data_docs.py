"""site/DATA.md must list every field of the report JSON, with the type the code gives it.

If a test here fails, change the table in site/DATA.md that it names, or the
dataclass in `cbw/models.py`, so the two agree.
"""

import json
from dataclasses import fields
from pathlib import Path

import pytest

from cbw.models import DateMention, Entry, Fact, Report

ROOT = Path(__file__).resolve().parents[1]
DATA_DOC = ROOT / "site" / "DATA.md"

JSON_TYPES = {
    "str": "string",
    "str | None": "string or null",
    "int": "integer",
    "int | None": "integer or null",
    "float | None": "number or null",
    "bool": "boolean",
    "Section": "string",
    "list[str]": "list of strings",
    "list[Entry]": "list of entries",
    "list[Fact]": "list of facts",
    "list[DateMention]": "list of dates",
}
"""How each Python annotation in `cbw/models.py` is written in DATA.md's Type column."""

TABLES = [
    ("## `data/reports/<report>.json`", Report),
    ("### Entry fields", Entry),
    ("### Date fields", DateMention),
    ("### Fact fields", Fact),
]
"""Each DATA.md heading and the dataclass its first table documents."""


def documented(heading):
    """Field name to Type cell, from the first table under a heading in DATA.md."""
    section = DATA_DOC.read_text(encoding="utf-8").split(heading + "\n", 1)[1].splitlines()
    start = next(i for i, line in enumerate(section) if line.startswith("|"))
    end = next((i for i, line in enumerate(section[start:], start) if not line.startswith("|")), len(section))
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in section[start:end]]
    assert rows[0][:2] == ["Field", "Type"], f"{heading}: the table needs Field and Type columns"
    return {row[0].strip("`"): row[1] for row in rows[2:]}


@pytest.mark.parametrize(("heading", "cls"), TABLES, ids=[cls.__name__ for _, cls in TABLES])
def test_data_doc_matches_code(heading, cls):
    """Every field is documented, nothing extra is, and each Type matches the code."""
    in_code = {f.name: JSON_TYPES[str(f.type)] for f in fields(cls)}
    assert documented(heading) == in_code, f"site/DATA.md, {heading}"


def test_missing_values_are_null():
    """No report stores a missing value as "", so readers check for missing one way."""
    blanks = []
    for path in sorted((ROOT / "data" / "reports").glob("*.json")):
        report = json.loads(path.read_text(encoding="utf-8"))
        objects = [report, *report["entries"]]
        objects += [item for e in report["entries"] for item in e["facts"] + e["dates"]]
        blanks += [f"{path.name}: {k}" for obj in objects for k, v in obj.items() if v == ""]
    assert blanks == []


def test_business_ids_name_business_pages():
    """Each entry's business_id is its business page's address, and no two entries in a report share one.

    A key is not enough to follow a business: Starbucks entries take " #2" and
    " #3" in different orders from report to report, but each keeps its id.
    """
    for path in sorted((ROOT / "data" / "reports").glob("*.json")):
        ids = [e["business_id"] for e in json.loads(path.read_text(encoding="utf-8"))["entries"]]
        assert len(set(ids)) == len(ids), path.name
        assert [i for i in ids if not (ROOT / "site" / "businesses" / f"{i}.md").exists()] == [], path.name
