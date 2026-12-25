{#
  The home page, site/index.md. Written in the maintainer's voice (AGENTS.md allows first person here).

  Values filled in by cbw/site.py:
    site_title      the site's name
    repo            GitHub "owner/name"
    subscribe_url   where to sign up by email, or ""
    latest_page     link to the latest report's page
    latest_date     the latest report's date, written out ("December 14, 2026")
    tracked         businesses in any report (0 leaves out the counts)
    listed          businesses in the latest report
    sections        report section heading -> link to it on the latest report's page
#}
{% import "links.md" as links %}
{% set latest_report = "[Report of " ~ latest_date ~ "](" ~ latest_page ~ ")" %}
{% macro section(title, text) %}{% if title in sections %}[{{ text }}]({{ sections[title] }}){% endif %}{% endmacro %}
# {{ site_title }}

**See which Central New York businesses are opening, hiring, expanding, cutting jobs, or closing.**

**[Read the latest report]({{ latest_page }})** or **[subscribe for updates on Substack]({{ subscribe_url }})**. It's free and always will be.

## About
Every month, the [New York State Department of Labor](https://dol.ny.gov/) publishes a report tracking business activity across Central New York (Onondaga, Cayuga, Cortland, Madison, and Oswego counties). Covering openings, hiring events, expansions, layoffs, and closings, it's one of the best early looks at where local jobs are headed and how our regional economy is evolving.

But because the report is a lengthy PDF, it's tough to actually use. New updates aren't highlighted, meaning you have to compare files line-by-line to spot what changed - and once a new report comes out, the old one disappears, taking valuable business history with it. On top of that, important details like upcoming dates and job numbers are stuck in plain text rather than easy-to-read charts or calendars.

This site turns that public data into an easy-to-use tool:
- **Job seekers** can pinpoint growing companies and upcoming hiring events before roles hit major job boards.
- **Local vendors and sales teams** can spot expanding businesses early and offer their services right when they're needed.
- **Recruiters** can track layoffs and shifting talent needs across the region.
- **Journalists, researchers, and curious locals** can follow regional economic trends and keep tabs on the businesses changing in their community.

Each month, the state's report is archived here, compared against the previous edition to flag what's new, turned into easy-to-scan visuals for key dates and numbers, and organized with a dedicated page for each business. All job counts, wages, and dates come directly from the state's report. {% if tracked %}So far, that includes **{{ tracked }}** businesses with **{{ listed }}** of them in the [latest report, from {{ latest_date }}]({{ latest_page }}).{% endif +%}

## Find what you need

{% set jobs = [section("Hiring now", "Businesses hiring now"), section("Jobs announced, hiring later", "Businesses with jobs announced, hiring later")] | select | join(" · ") %}
- **Looking for work:** {{ jobs or latest_report }}
- **Researching a business:** [A page for every business](businesses/)
- **Tracking layoffs and closings:** {{ section("Layoffs and closings", "Layoffs and closings in the latest report") or latest_report }}
- **Following the local economy:** {{ latest_report }}
- **Reading past reports:** [All reports, with what changed in each](reports/)
- **Using the data:** [Download every business as a spreadsheet (CSV file)](data/entries.csv) · [The code on GitHub](https://github.com/{{ repo }})

## Get each new report

{% if subscribe_url %}
- **By email:** [Subscribe by email on Substack]({{ subscribe_url }}). It's free.
{% endif %}
- **In a feed reader app:** [RSS feed of new reports](feed.xml). [What is a feed?]({{ links.feeds }})

## How it's made

**It all starts with the state's report.** Every business listing comes from the Department of Labor's report, and every report page here links to the original PDF.

**The numbers are theirs, not mine.** Job counts, pay, dollar amounts, and dates are taken word for word from the report. Before a new report goes up, the site checks that each one appears in the state's entry for that business. It can still put a correct number under the wrong label, so check the original before you make a big decision.

**This site was built with the help of AI but does not run on AI.** I made it with [Claude, an AI model made by Anthropic]({{ links.claude }}). But when a new report comes in, no AI chatbot reads it, summarizes it, or writes about it. Fixed rules, plus a grammar tool locked to one version, pull each listing from the report, so the same report always gives the same result. I keep it running myself: I fix what breaks, make the upgrades, and review each newsletter before it goes out.

**Why AI?** This site has a page for every business, a calendar, charts described in text for screen readers, and more than 170 automatic checks. That's usually a job for a small team. I'm one person doing this in my spare time. AI let me build it to that standard in about two weeks, and it's why I can keep it free.

[How it works and how it's checked](about.html)

**Why I built this.** When I moved to Syracuse, this report was the best guide I found to which local businesses were growing, and which to steer clear of. I used it to choose businesses to reach out to before they posted jobs. Keeping up with it by hand was hard, so I built this, and I made it free so others could use it too.

*Quinn McHugh*

## Acknowledgements

This site exists because of the people at the New York State Department of Labor who research and keep this record. Every business listing here starts with their work.

{# The two spaces at the end of the next five lines are line breaks. Keep them. #}
**Report prepared by:**  
New York State Dept. of Labor  
Division of Policy, Strategy & Research  
450 South Salina Street, Room 300  
Syracuse, NY 13202  
(315) 479-3391

[Find the state's latest report and other Central New York job data]({{ links.dol_region }})

CNY Business Watch is independent. It is not affiliated with or endorsed by the Department of Labor. Please send questions about this site to me, not to them. [How to report a mistake on this site](about.html#found-a-mistake)
