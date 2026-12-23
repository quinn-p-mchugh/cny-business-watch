{#
  The About page, site/about.md. Written in the maintainer's voice (AGENTS.md allows first person here).

  Values filled in by cbw/site.py:
    site_title         the site's name
    repo               GitHub "owner/name"
    warn_url           what a WARN notice is
    min_entries        fewest entries a report can have before it's held back
    max_unnamed_share  largest share of entries without a business name before a report is held back (0.1 for 10%)
#}
{% import "links.md" as links %}
---
title: "How {{ site_title }} works"
---

# How {{ site_title }} works

## Where the information comes from

Everything here comes from one source: the report on business expansions, contractions, and labor disputes in Central New York that the New York State Department of Labor's Division of Policy, Strategy & Research prepares. The state posts it on [the Department of Labor's page for the report]({{ links.dol_report }}). Each new report replaces the last one there.

The site checks that page every weekday afternoon and evening. When a new report appears, it saves the PDF and rebuilds every page. You can find each saved PDF in [the list of every report on the home page](./#every-report).

## How a report becomes these pages

1. The site reads the text of the PDF.
2. It splits the text into one entry per business, in the report's own sections.
3. Fixed rules pick out job counts, pay, dollar amounts, and dates. A grammar tool called [spaCy]({{ links.spacy }}) helps tell what each number refers to, such as 400 jobs or $400 million, and which words are town names. It is locked to one version, so it can't change on its own. It is not a chatbot and writes nothing. The same report always gives the same result.
4. It compares each business with the report before. A business counts as updated only when a fact changes: its stage, a date, jobs, workers, pay, money, a [WARN notice]({{ warn_url }}) (the warning New York requires before large layoffs), or its section. Changes to wording alone aren't listed.
5. It writes the report page, a page for every business, the charts, and the spreadsheet.

## How it's checked

- **Every figure must be in the state's words.** Each job count, pay rate, dollar amount, and date must appear word for word in that business's entry. If even one doesn't, the whole report is held back from the site and I get an alert.
- **A report that looks broken is held back.** That covers one with fewer than {{ min_entries }} entries, one where more than {{ "%.0f%%" | format(max_unnamed_share * 100) }} of entries have no business name, and one missing its expansions or layoffs section.
- **Automatic checks run every time the code changes.** There are more than 170. One rebuilds every saved report from scratch and checks that the result matches what's on the site.
- **I review each newsletter before it goes out.** The website updates on its own, so it relies on the checks above.

What the checks can't catch: a correct number under the wrong label. The labels around the state's figures, such as New, Updated, a project's stage, and totals, are this site's. Check the original before you make a big decision.

## How AI was used

This site was built with the help of AI but does not run on AI. I made it with [Claude, an AI model made by Anthropic]({{ links.claude }}). But when a new report comes in, no AI chatbot reads it, summarizes it, or writes about it. I keep it running myself: I fix what breaks, make the upgrades, and review each newsletter before it goes out.

## Found a mistake?

Please [report a mistake on GitHub](https://github.com/{{ repo }}/issues). You'll need a free GitHub account ([how to create a GitHub account]({{ links.github_signup }})). Tell me the business, the report's date, and what looks wrong.

## The code and the data

Anyone can read and reuse [the code on GitHub](https://github.com/{{ repo }}) or [download the data as a spreadsheet (CSV)](data/entries.csv).

[Back to the {{ site_title }} home page](./)
