{#
  One business's page, docs/companies/<slug>.md. The order: description, key facts, the latest entry
  (what is true now), the timeline, then every report's entry, newest first.

  Values filled in by cbw/knowledge.py:
    page_title    the title for the site's front matter, or "" for none
    title         the page heading
    top           a line of links under the heading, or ""
    description   what the maintainer wrote about the business (config/business_metadata.toml): .text, .source; or none
    facts         .status (see "status" below), .industry, .where, .address, .reports (.count, .first, .last),
                  .warn (true when a WARN notice was filed), .warn_note
    latest        .report, .url, .still_listed, .change (see "change" below, or none), .quote
    timeline      the chart, as HTML ("" when there is none), and .groups: year -> sentences, newest first
    history       each report that lists it, newest first: .heading, .url, .first (its first report),
                  .section, .text, .change, .moved (the section it moved to, or ""), .diff
    only          when one report lists it: .heading, .url; otherwise none
#}
{% macro link(text, url) %}{% if url %}[{{ text }}]({{ url }}){% else %}{{ text }}{% endif %}{% endmacro %}
{#
  What changed in a report, compared with the report before it, naming that report.
  change.report and change.url name the report before; change.same is true when the wording is the same;
  change.facts says what changed, or "" when only the wording did.
#}
{% macro change_line(change) -%}
{% set report = link("report of " ~ change.report, change.url) %}
{% if change.same %}
No change from the {{ report }}.
{%- else %}
**Changed since the {{ report }}:** {{ change.facts or "Only the wording changed. No dates, figures, or stages changed." }}
{%- endif %}
{%- endmacro %}
{#
  Where a business stands: its stage, and its next date while that date is still ahead.
  status.listed is false once later reports no longer list it; status.last_report then names the last one.
#}
{% macro status_line(status) -%}
{% if status.listed %}
{{ status.stage or "Listed" }}{% if status.expected %}, expected {{ status.expected }}{% endif %}
{%- else %}
No longer on the state's list. Last listed in the {{ status.last_report[0] | lower }}{{ status.last_report[1:] }}
{%- endif %}
{%- endmacro %}
{% if page_title %}
---
title: "{{ page_title }}"
---

{% endif %}
# {{ title }}

{% if top %}
{{ top }}

{% endif %}
{% if description %}
**Description:** {{ description.text }}{% if description.source %} ([source]({{ description.source }})){% endif +%}

{% endif %}
## Key facts

- **Status:** {{ status_line(facts.status) }}
{% if facts.industry %}
- **Industry:** {{ facts.industry }}
{% endif %}
{% if facts.where %}
- **Where:** {{ facts.where }}
{% endif %}
{% if facts.address %}
- **Address:** {{ facts.address }}
{% endif %}
- **Listed in:** {% if facts.reports.count > 1 %}{{ facts.reports.count }} reports, {{ facts.reports.first }} to {{ facts.reports.last }}{% else %}1 report, {{ facts.reports.first }}{% endif +%}
{% if facts.warn %}
- **WARN notice filed:** yes ({{ facts.warn_note }})
{% endif %}

## Latest entry

*From the state Department of Labor's {{ link("report of " ~ latest.report, latest.url) }}{% if latest.still_listed %}, the latest.*{% else %}. Later reports no longer list it.*{% endif +%}

{% if latest.change %}
{{ change_line(latest.change) }}

{% endif %}
> {{ latest.quote }}

## Timeline

{% if timeline.chart %}
{{ timeline.chart }}

{% else %}
{% for year, found in timeline.groups.items() %}
- **{{ year }}**
{% for line in found %}
  - {{ line }}
{% endfor %}
{% endfor %}

{% endif %}
{% if history %}
## History

{% for report in history %}
### {{ link(report.heading, report.url) }}

{% if report.first %}
Listed under {{ report.section }}.

> {{ report.text }}

{% else %}
{{ change_line(report.change) }}

{% if not report.change.same %}
{% if report.moved %}Moved to {{ report.moved }}. {% endif %}What changed (removed words struck through, added words in bold):

> {{ report.diff }}

{% endif %}
{% endif %}
{% endfor %}
{% else %}
Listed only in {{ link("t" ~ only.heading[1:], only.url) }}.

{% endif %}
Source: the New York State Department of Labor's report on Central New York employers (Expansions, Contractions and Labor Disputes).
