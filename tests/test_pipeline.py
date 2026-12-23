"""End-to-end: `build` and `newsletter` on a copy of the archive reproduce the committed output.

The same run is traced, and ARCHITECTURE.md must list every module and every
file a module opened. See ARCHITECTURE.md, "Files each module opens".
"""

import os
import re
import shutil
import sys
from pathlib import Path

import jinja2
import pytest
from conftest import ROOT

import pipeline
from cbw.archive import archived_pdfs
from cbw.site import SiteInfo

TEXT_SUFFIXES = {".md", ".html", ".json", ".csv", ".xml", ".yml", ".txt", ".js"}
"""Files compared byte for byte. Images are left out: fonts can render differently between machines."""


def text_files(folder):
    """Paths of the text files under `folder`, relative to it."""
    return {p.relative_to(folder) for p in folder.rglob("*") if p.is_file() and p.suffix in TEXT_SUFFIXES}


ARCHITECTURE = ROOT / "ARCHITECTURE.md"
COMMANDS_RUN = {"build", "newsletter"}
"""The commands the fixture runs. Rows for other commands are checked only for existence."""

opened: dict[tuple[str, str, str], set[str]] | None = None
"""While recording: (file, module, "reads" or "writes") to the commands that opened it."""


def module_and_command(frame):
    """The innermost project module on the call stack, and the `pipeline.py` command running."""
    module = command = None
    while frame:
        path = Path(frame.f_code.co_filename)
        if module is None and path.suffix == ".py" and path.is_relative_to(ROOT) and "tests" not in path.parts:
            module = path.relative_to(ROOT).as_posix()
        if path == ROOT / "pipeline.py" and frame.f_code.co_name.startswith("cmd_"):
            command = frame.f_code.co_name.removeprefix("cmd_")
        frame = frame.f_back
    return module, command


def doc_name(path, roots):
    """How ARCHITECTURE.md names a file: `config/` files and top-level files in full, else their folder."""
    for root in roots:
        if path.is_relative_to(root):
            parts = path.relative_to(root).parts
            if parts[0] == "config" or len(parts) == 1:
                return "/".join(parts)
            return parts[0] + "/"
    return None


def record_open(event, args):
    """Audit hook: note each project file opened while `opened` is set."""
    if event != "open" or opened is None or not isinstance(args[0], str | os.PathLike):
        return
    path, mode, flags = Path(os.fsdecode(args[0])).resolve(), args[1], args[2]
    name = doc_name(path, record_open.roots)
    if name is None or path.suffix in {".py", ".pyc"} or name.startswith("."):
        return
    writes = any(c in mode for c in "wax+") if isinstance(mode, str) else bool(flags & (os.O_WRONLY | os.O_RDWR))
    module, command = module_and_command(sys._getframe(1))
    if module and command:
        opened.setdefault((name, module, "writes" if writes else "reads"), set()).add(command)


def clear_caches():
    """Empty `cbw`'s `functools` and Jinja template caches, so the traced run opens files earlier tests already read."""
    for name, mod in list(sys.modules.items()):
        if name == "cbw" or name.startswith("cbw."):
            for obj in vars(mod).values():
                if callable(getattr(obj, "cache_clear", None)):
                    obj.cache_clear()
                elif isinstance(obj, jinja2.Environment) and obj.cache is not None:
                    obj.cache.clear()


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """Run `build` and `newsletter` in a fresh folder holding only the inputs a run reads, recording file opens."""
    global opened  # noqa: PLW0603
    root = tmp_path_factory.mktemp("repo")
    for name in ("archive", "config/prompts"):
        shutil.copytree(ROOT / name, root / name)
    shutil.copy(ROOT / "config" / "newsletter.toml", root / "config")
    record_open.roots = (root.resolve(), ROOT)
    if not getattr(sys, "_cbw_hook", False):  # an audit hook cannot be removed, so add it once
        sys.addaudithook(record_open)
        sys._cbw_hook = True
    clear_caches()
    opened = {}
    try:
        with pytest.MonkeyPatch.context() as mp:
            mp.delenv("OPENROUTER_API_KEY", raising=False)
            mp.delenv("GITHUB_OUTPUT", raising=False)
            paths, site = pipeline.Paths(root), SiteInfo(pipeline.DEFAULT_REPO)
            pipeline.cmd_build(paths, site)
            draft = pipeline.cmd_newsletter(paths, site, None)
        trace = opened
    finally:
        opened = None
    return root, draft, trace


@pytest.mark.parametrize("folder", ["site", "data", "newsletter"])
def test_a_fresh_run_reproduces_the_committed_output(built, folder):
    """If this fails, the code changed the output: run `build` and `newsletter`, and commit what they write."""
    root, _, _ = built
    made, committed = text_files(root / folder), text_files(ROOT / folder) - {Path("DATA.md")}  # written by hand
    if folder == "newsletter":
        # A run drafts only the newest edition; drafts of earlier editions stay committed.
        assert made <= committed, f"Draft not committed: {sorted(map(str, made - committed))}"
    else:
        assert made == committed
    differ = [str(p) for p in sorted(made) if (root / folder / p).read_bytes() != (ROOT / folder / p).read_bytes()]
    assert not differ, f"Rebuild and commit: {differ[:10]}"


def test_newsletter_drafts_the_latest_edition_and_says_why_ai_is_off(built):
    root, draft, _ = built
    assert draft == root / "newsletter" / f"{archived_pdfs(ROOT / 'archive')[-1].stem}.md"
    assert "AI paragraphs are turned off in newsletter.toml." in (root / "newsletter-notes.md").read_text()
    assert not (root / "problems.md").exists()


def table_rows(heading):
    """The cells of each body row of the first table under a heading in ARCHITECTURE.md."""
    section = ARCHITECTURE.read_text(encoding="utf-8").split(heading, 1)[1].splitlines()
    start = next(i for i, line in enumerate(section) if line.startswith("|"))
    end = next((i for i, line in enumerate(section[start:], start) if not line.startswith("|")), len(section))
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in section[start:end]]
    return rows[2:]  # skip the header and the --- line


def names(cell):
    """The `code` names in a table cell."""
    return re.findall(r"`([^`]+)`", cell)


def test_every_module_is_in_architecture_md():
    """If this fails, add the module to (or remove it from) "Every module" in ARCHITECTURE.md."""
    documented = {names(row[0])[0] for row in table_rows("### Every module")}
    actual = {p.relative_to(ROOT).as_posix() for p in (ROOT / "cbw").rglob("*.py") if p.name != "__init__.py"}
    actual.add("pipeline.py")
    assert sorted(actual - documented) == [], "Missing from ARCHITECTURE.md, Every module"
    assert sorted(documented - actual) == [], "In ARCHITECTURE.md, Every module, but not in the code"


def documented_opens():
    """ARCHITECTURE.md's "Files each module opens", as (file, module, reads or writes) to (commands, conditional).

    A row is conditional when its "During" cell has words besides the commands, such as "when AI paragraphs are on".
    """
    rows = {}
    for cells in table_rows("### Files each module opens"):
        file, module, access, during = cells
        conditional = bool(re.sub(r"`[^`]+`|,|\s", "", during))
        rows[(names(file)[0], names(module)[0], access)] = (set(names(during)), conditional)
    return rows


def without_compare_reads(trace):
    """Drop a module's reads of a folder it also writes: that is `write_if_changed` comparing, not an input."""
    return {key: c for key, c in trace.items() if not (key[2] == "reads" and (key[0], key[1], "writes") in trace)}


def test_architecture_md_lists_every_file_each_module_opens(built):
    """If this fails, a module now opens a file the docs don't say it does, or no longer opens one they say it does.

    Fix "Files each module opens" in ARCHITECTURE.md, and the Level 3 diagram if a stage gained or lost an input.
    Rows for commands this test doesn't run (`fetch`, `inbox`), and conditional rows ("when AI paragraphs are on"),
    are checked only for existence: a trace sees only the code that runs.
    """
    trace = without_compare_reads(built[2])
    documented = documented_opens()
    in_scope = {key: during & COMMANDS_RUN for key, (during, cond) in documented.items() if not cond}
    in_scope = {key: during for key, during in in_scope.items() if during}
    missing = [f"{f} | {m} | {a} | {sorted(c)}" for (f, m, a), c in trace.items() if in_scope.get((f, m, a)) != c]
    stale = [f"{f} | {m} | {a} | {sorted(c)}" for (f, m, a), c in in_scope.items() if (f, m, a) not in trace]
    assert not missing, "Add or correct in ARCHITECTURE.md, Files each module opens:\n" + "\n".join(missing)
    assert not stale, "Not opened in this run; remove or correct in ARCHITECTURE.md:\n" + "\n".join(stale)
    paths = pipeline.Paths(ROOT)
    written = {doc_name(getattr(paths, p), (ROOT,)) for p, v in vars(pipeline.Paths).items() if isinstance(v, property)}
    for file, module, _ in documented:
        assert (ROOT / module).is_file(), f"ARCHITECTURE.md names {module}, which does not exist"
        assert (ROOT / file).exists() or file in written, f"ARCHITECTURE.md names {file}, which no code uses"
