# AGENTS.md

Instructions for AI coding agents working on CNY Business Watch. People should start with the [README](README.md). This file covers what an agent needs and links to the human docs rather than repeating them, as the [AGENTS.md format](https://agents.md/) suggests. Its layout follows GitHub's [lessons from over 2,500 AGENTS.md files](https://github.blog/ai-and-ml/github-copilot/how-to-write-a-great-agents-md-lessons-from-over-2500-repositories/): commands first, then structure, style, and boundaries.

Each rule either links its source or is marked **house rule**: a decision the maintainer made for this project.

## Commands

```bash
pip install -r requirements.txt          # also installs spaCy's English model
python pipeline.py build                 # rebuild data and site from archive/
python pipeline.py newsletter            # write newsletter/<latest>.md
```

While iterating, run only the tests for what you changed, as [temporalio/sdk-python](https://github.com/temporalio/sdk-python/blob/main/AGENTS.md) and [pydantic/pydantic-ai](https://github.com/pydantic/pydantic-ai/blob/main/AGENTS.md) advise. For example:

```bash
python -m pytest -q tests/test_newsletter.py -k grace
```

Then run every check CI runs before saying a change is done:

```bash
ruff check . && ruff format --check . && pydoclint cbw pipeline.py scripts && mypy && python -m pytest -q && pip-audit -r requirements.txt --require-hashes --disable-pip --ignore-vuln CVE-2026-137940
```

When a change to the report is intended, refresh the golden file, then read the diff of `tests/golden/`:

```bash
UPDATE_GOLDEN=1 python -m pytest -q tests/test_compare_and_report.py
```

## Where things are

- `cbw/`: the pipeline, one module per job. [ARCHITECTURE.md](ARCHITECTURE.md) lists every module and the data passed between them.
- `cbw/newsletter/`: the newsletter and the full report, drawn by the same code.
- `templates/`: the wording and layout of the website and the newsletter, as Jinja templates that `cbw/templates.py` fills in. Edit a page's words there, not in Python. [templates/README.md](templates/README.md) says which file is which page.
- `config/*.toml`: words and places the parser uses. `config/newsletter.toml`: limits, labels, and windows. `templates/newsletter/layout.md`: the newsletter's own words and the order of its sections. `config/prompts/`: what the AI is asked to write. [CONTRIBUTING.md](CONTRIBUTING.md) says which file fixes which symptom.
- `archive/`: DOL's PDFs, one per report. `inbox/`: new PDFs waiting to be processed.
- `site/` (the website) and `newsletter/`: written by the pipeline. Do not edit them by hand; change the code or config and rebuild. The one exception is `site/DATA.md`, which is written by hand.
- `tests/golden/`: the expected full report. `tests/test_docstrings.py`: fails on a function or class without a docstring.

## Boundaries

**Always**
- Run the checks above, and show their output.
- Fix plain errors within the task without asking. Bring judgment calls to the maintainer.
- Read the full diff after a merge, a conflict, or a scripted edit. A script once emptied CHANGELOG.md, and it reached `main`.
- If output changes, run `build` and `newsletter`, and commit the regenerated files with the code. `tests/test_pipeline.py` fails until you do.
- Update README.md, ARCHITECTURE.md, and CHANGELOG.md in the same change when behavior changes. `tests/test_pipeline.py` fails when ARCHITECTURE.md's module list or "Files each module opens" table disagrees with the code; fix the doc it names, and check the Level 3 diagram still matches. Keep the changelog for people, grouped as Added, Changed, and Fixed under an Unreleased heading ([Keep a Changelog](https://keepachangelog.com/en/1.1.0/)).

**Ask the maintainer first**
- Any change to what readers see: wording, labels, headings, sections, order, or chart design. Give the reason and the evidence with the proposal.
- A new dependency or tool. Dependencies live in `pyproject.toml`; `requirements.txt` is generated from it (CONTRIBUTING.md, "Upgrading dependencies"). Never edit it by hand.
- Changing a lint limit, a test's expectation, or the golden file beyond what the task asked for.
- Merging to `main`, which publishes `site/` to the website.

**Never**
- Commit secrets. `OPENROUTER_API_KEY` is a GitHub Actions secret. "Never commit secrets" was the most common helpful rule in GitHub's study.
- Commit personal data, such as a reader's email address or survey answer. Git history keeps what a later commit deletes.
- Reword a quote from DOL's report. Quotes are word for word.
- Skip, disable, or loosen a test to get a green run.
- Update the golden file without reading its diff.

## How to work with the maintainer

These come from mistakes made earlier in this project. **House rules.**

- **Do the main goal first.** Before finishing, reread the original request and check the result against it.
- **Confirm words with two meanings before building.** "Launch issue" once meant a GitHub issue, and a newsletter issue was built. If the risk is small, say which meaning you used and continue.
- **Answer every question asked.** Before moving on, check that each question in the maintainer's message has an answer. Do not fold an answer into the end of a long reply.
- **When asked for the best approach, recommend one.** Give the recommendation, the sources, and what it costs. Do not hand back a menu of options.
- **Give context for every proposal.** Say what problem it solves and how you know, so the maintainer can decide without asking.
- **Push back** when a request has a weakness, with the reason and a source, then do what the maintainer decides.
- **Say what you removed and why,** including copy, files, and features.
- **Look for what exists before building.** Search this repository, then maintained libraries, then published standards. Build from scratch only after saying why those do not fit.
- **Do the smallest change that solves the problem.** Avoid unrelated cleanups in a behavior change. Add a dependency only if it clearly pays for itself and is actively maintained (see the [OpenSSF Scorecard "Maintained" check](https://github.com/ossf/scorecard/blob/main/docs/checks.md)). An unmaintained docstring checker was turned down for this reason.
- **Verify claims at the primary source.** Link it, and say when you are unsure. Before saying something does not exist, check the official docs or source code, and say where you looked.
- **Show evidence, not claims.** Report the command you ran and its output, or a screenshot ([Claude Code best practices](https://code.claude.com/docs/en/best-practices)). Read the rebuilt newsletter, not just the test results. For the interactive calendar, click a name, a bar, a dot, and a date label in a browser and check each opens the business's page. Earlier, chart links were reported as working when they were not. After a merge, open the live page: GitHub Pages once ran a quote into the line above it, because it reads Markdown differently from GitHub.

## What makes the newsletter and report useful

The first version restated DOL's report as one long list. Readers already have that report, so it added little. These rules exist to prevent that.

- **Lead with what changed.** The value is in the change since the last report, not the current state. Put the most important information first ([NN/g, inverted pyramid](https://www.nngroup.com/articles/inverted-pyramid/)). Each line says what changed ("Went from planned to open on June 22, 2026") before the background.
- **Summary first, details on request.** "In 60 seconds" leads to the sections, and each name links to its page ([NN/g, progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/)).
- **Orient new readers.** Explain what a number or status means before using it, as "How this works" does for New, Updated, and Off the list. "The first rule of plain language is: write for your audience" ([digital.gov](https://digital.gov/guides/plain-language)).
- **Tie each feature to a need.** Name the question a chart, column, or section answers for a reader. If another one already answers it, leave it out. Twelve charts were once cut to a few. **House rule.**
- **Cut noise.** These are **house rules**:
  - Count something as updated only when a fact changed: stage, date, jobs, workers, pay, money, WARN notice, or section. Wording-only edits are counted, not listed.
  - Fold businesses with no change into one line of names.
  - Leave out old news. Entries whose latest year is older than `[charts] recent_years` stay out of totals and the calendar. An entry with no year is dated by the report it has been unchanged since.
  - Call a date passed only after `[promises] grace_days`.
  - Treat the same name in a different town as a different business.
- **One source for every number.** The newsletter, the full report, and the charts must never disagree. Each number comes from one function: "updated" from `Comparison.updated` in `cbw/compare.py`, field changes from `cbw/changes.py`. Kent Beck's design rules include "no duplicated logic" ([Martin Fowler](https://martinfowler.com/bliki/BeckDesignRules.html)). The full report is the newsletter with `full_report_settings` (`cbw/newsletter/config.py`). Apart from navigation, it differs only in showing every entry, full quotes, and extra charts.
- **Settings, not code, for editorial choices.** Limits (per status: `max_new`, `max_updated`, `max_listed`), windows, and labels live in `config/newsletter.toml`; section order and the newsletter's own words live in `templates/newsletter/layout.md`. **House rule.**

## Writing that gets published

This covers the newsletter, the report, business pages, and chart text.

- **Start from what the reader needs. House rule.** Treat the maintainer's notes as background, not as copy to repeat. This is a free public service, so do not write like a business selling software.
- **Use plain words. House rule.** No jargon or idioms, such as "bet on businesses" or "sizing up a business".
- **Keep the words already agreed. House rule.** Write "business", not "company" or "employer", and "report", not "edition", everywhere: text readers see, names in code, data fields, and file and web addresses, such as `site/businesses/`. The only exceptions are DOL's quotes and proper names, such as "Oswego Beverage Company".
- **Publish only claims you have checked. House rule.** This matters most for claims about accuracy, coverage, and how AI is used.
- **Labels say exactly what they mean.** Headings and labels describe their topic or purpose ([WCAG 2.4.6](https://www.w3.org/WAI/WCAG21/Understanding/headings-and-labels.html)).
  - Name the report by its date: "compared with the report of January 22, 2025", not "the report" or "last time".
  - Avoid catch-all labels like "Other dated items", "Facts", or a bare "Now open". Group items and say what each date marks ("Opened: September 14, 2026").
- **Link text names the destination** ([WCAG 2.4.4](https://www.w3.org/WAI/WCAG21/Understanding/link-purpose-in-context.html)). A business's name links to its page.
- **One idea per sentence.** Use headings so readers can scan ([digital.gov](https://digital.gov/guides/plain-language/writing/clear-short)).
- **Be consistent.** The same thing looks the same everywhere ([NN/g, consistency and standards](https://www.nngroup.com/articles/consistency-and-standards/)):
  - a status is always its emoji and its word ("🆕 New", "🔄 Updated", "➖ Off the list");
  - a business is always its bold name and town ("**Byrne Dairy & Deli (Camillus)**");
  - DOL's sentence is always quoted under the line, in straight double quotes (`quoted` in `cbw/prose.py`). Double quotes inside DOL's words become single quotes, a quote within a quote; the words never change. **House rule.**
- **Never use color or an emoji alone to carry meaning** ([WCAG 1.4.1](https://www.w3.org/WAI/WCAG21/Understanding/use-of-color.html)).
- **Capitalize after a label's colon.** The first word after a label, bold or not, starts with a capital: "**Status:** Opened", "**🆕 New**: Not in the previous report". Inside a sentence, capitalize only when a full sentence follows ([APA Style](https://apastyle.apa.org/learn/faqs/colon-use)), so "comes from one source: the report on..." stays lowercase. Proper names keep their own spelling, such as "onsemi". `tests/test_style.py` checks bold labels and quote marks in the published pages. **House rule.**
- **Use the serial (Oxford) comma:** "jobs, workers, and pay" ([APA Style](https://apastyle.apa.org/style-grammar-guidelines/punctuation/serial-comma)).
- **No em dashes, curly apostrophes, or ellipsis characters. House rule.** Write `'`, not `’`, and `...`, not `…`. Tests fail if one appears in the report, the newsletter, or a chart page. This covers the text we write; the website theme turning straight quotes curly when it displays them is fine.
- **Dates:**
  - Write dates in full in text: "October 1, 2026".
  - Charts use short months, "Oct 1, 2026", through `short_months` in `cbw/prose.py`. The GOV.UK style guide allows truncated months "when space is an issue" ([GOV.UK A to Z](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/style-guides/a-to-z-style-guide/)). Alt text keeps full months.
- **Outreach copy stays factual and in the third person.** This is the note about the maintainer's work at the top and end of `templates/newsletter/layout.md` and in `templates/footer.html`. The exceptions are the home page and the About page (`templates/home.md` and `templates/about.md`), which the maintainer signs and writes in the first person: the intro, "How it's made", "Why I built this", and the whole About page. **House rule.**

## Charts

- **Two-part text alternative.** Give every chart a short alt text and a long text version of its data ([W3C, complex images](https://www.w3.org/WAI/tutorials/images/complex/)). `ChartInfo` in `cbw/charts.py` carries both.
- **3:1 contrast.** Marks needed to read a chart need 3:1 contrast against the background, unless text labels give the same information ([WCAG 1.4.11](https://www.w3.org/WAI/WCAG21/Understanding/non-text-contrast.html)). The closings orange, `#e5652a`, is 3.37:1 against white.
- **Desaturate context.** Emphasize what readers care about and desaturate the rest ([Datawrapper](https://www.datawrapper.de/blog/emphasize-with-color-in-data-visualizations)). On the calendar, items ahead are full color and past items have a faded fill with a full-color outline.
- **One window, two views.** The calendar opens on a window set in `config/newsletter.toml`: 90 days back and 365 ahead. Entries dated before it are left out of both. The website version scrolls forward beyond it; the newsletter image lists later items as text under it. **House rule.**

## Code

- **Docstrings follow the [Google Python Style Guide, section 3.8](https://google.github.io/styleguide/pyguide.html#38-comments-and-docstrings):**
  - a summary line, then `Args:`, `Returns:` (or `Yields:`), and `Raises:` where they apply;
  - module-level constants get a docstring on the line after them;
  - `pydoclint` checks that the sections match the signature;
  - `tests/test_docstrings.py` currently requires a docstring on every function and class.
- **Prefer small, focused functions** ([Google Python Style Guide, 3.18](https://google.github.io/styleguide/pyguide.html#318-function-length)). Here `ruff` fails a function with more than 25 statements, 6 arguments, or a complexity above 8 (`pyproject.toml`). Split at a natural seam instead of raising the limit.
- **Fix the cause, then apply the fix everywhere it belongs. House rule.** Change the shared function or style, not one copy of it.
- **Match the method to the number of cases. House rule.** A few exceptions go in a short list, as business names do in `config/names.toml`. A general method is for cases that keep growing. A fix must not change past reports by accident, so rebuild and read what moved.
- **No duplicated logic** ([Beck's design rules](https://martinfowler.com/bliki/BeckDesignRules.html)). Before writing a helper, search `cbw/` for one that already does the job.
- **Grounded or flagged. House rule.** Each extracted figure and date must appear in its paragraph (`ungrounded`, `cbw/checks.py`, tested on every report). Our labels around them aren't checked. `review_notes` flags a date or dollar figure picked from several. Fix wrong figures in the parsing code; use `config/*.toml` only for what parsing can't infer, like capitalization.
- **Pin a fix with a test** that fails before the fix and passes after it. For a parser or data fix, add a regression test with counts checked by hand against the PDF (CONTRIBUTING.md, "When the parser breaks").

## More sources

Rules above link their sources. These shaped the file as a whole.

- [Claude Code docs: CLAUDE.md and AGENTS.md](https://code.claude.com/docs/en/memory)
- [Anthropic: using CLAUDE.md files](https://www.claude.com/blog/using-claude-md-files)
- Example files: [apache/airflow](https://github.com/apache/airflow/blob/main/AGENTS.md), [openai/openai-agents-python](https://github.com/openai/openai-agents-python/blob/main/AGENTS.md)
