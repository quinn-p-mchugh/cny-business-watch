{#
  The page of all reports, docs/editions/index.md.

  Values filled in by cbw/site.py (reports_markdown):
    reports   every report, newest first:
                .name      the report page's title ("Report of December 14, 2026")
                .date      the report's date, written out
                .page      link to the report's page
                .table     link to the report's searchable table
                .pdf       link to the state's original PDF
                .listed    businesses in the report
                .counts    new, updated, off the list, new jobs announced, and workers
                           affected by new layoffs, as text; empty for the first report
                .left_out  what the jobs columns leave out, or ""
#}
---
title: "All reports"
---

# All reports

[Back to the home page](../)

The New York State Department of Labor puts out a new report every few weeks. Each one replaces the last on the state's website, so this site saves every one. Newest first.

Each row says what changed since the report before it:

- **New**: businesses that weren't in the report before.
- **Updated**: businesses where a fact changed, such as a date, a job count, or a project's stage.
- **Off the list**: businesses the state stopped listing. That usually means it's old news, not that plans fell through.
- **New jobs announced** and **Workers affected by new layoffs**: the numbers given for the new businesses, added up. Businesses that give no number count as zero.

To follow one business from report to report, use [the table of every business](../companies/).

| Report | Businesses listed | New | Updated | Off the list | New jobs announced | Workers affected by new layoffs | Searchable table | State's PDF |
|---|--:|--:|--:|--:|--:|--:|---|---|
{% for r in reports %}
| [{{ r.name }}]({{ r.page }}) | {{ r.listed }} | {% if r.counts %}{{ r.counts | join(" | ") }}{% else %}No earlier report | No earlier report | No earlier report | No earlier report | No earlier report{% endif %} | [Table of {{ r.date }}]({{ r.table }}) | [PDF of {{ r.date }}]({{ r.pdf }}) |
{% endfor %}
{% set notes = reports | selectattr("left_out") | list %}
{% if notes %}

Left out of the jobs columns, as on the charts:

{% for r in notes %}
- {{ r.name }}: {{ r.left_out }}.
{% endfor %}
{% endif %}
