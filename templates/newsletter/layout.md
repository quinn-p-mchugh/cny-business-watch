{#
  The newsletter and each report page (site/reports/), from the title to the last line.

  Type your own words right here. A line like {{ part("hiring") }} is a part the code builds from the
  state's report. Move the line to move that part, or delete it to leave the part out. A part with
  nothing to show this time prints nothing.

  To give a part your own heading, name it: {{ part("calendar", heading="Timeline") }}. The charts
  get short headings this way, since each image carries its full title.

  To put your words under a part's heading, wrap them like this:
      {% call part("cutting") %}
      Your words.
      {% endcall %}
  They show right under the heading, and are left out along with the part when it's empty.

  The parts:
    brief      "In 60 seconds": what changed, naming every new business
    calendar   the timeline of every dated entry
    businesses the chart of businesses adding and cutting the most jobs (the newsletter leaves it
               out; the draft's issue offers it with the other charts)
    hiring, later, openings, cutting, building    the sections set in newsletter.toml, [[audience]], by their id
    events     job fairs, public hearings, and other dated events
    rest       "Other news": current entries that fit none of the sections
    dropped    "Off the list": businesses the last report listed and this one doesn't
    promises   "Coming up": dates in the next few months

  Values filled in by cbw/newsletter/render.py:
    full          true for the website's report page, false for the newsletter
    name          the newsletter's name (newsletter.toml)
    month         the report's month, such as "December 2026"
    report        the report page's title ("Report of December 14, 2026")
    previous      the previous report: .date, .page; or none
    next          the next report: .date, .page; or none
    date          the report's date, written out
    tags          each status with its mark, such as tags.new ("🆕 New"), tags.updated, tags.dropped, tags.listed
    warn_note     what a WARN notice is, with a link to the state's page
    survey_url    the reader survey's address, or "" (newsletter.toml, [survey] url)
    site_url      the website's address
    table         link to the searchable table of this report
    report_url    link to the full report on the website
    pdf_url       link to the state's PDF
    models        the AI models that wrote summaries, joined by commas, or ""
    on_this_page  "On this page", a line of links to the headings below it, on the website's
                  report page only
#}
{% if not full %}
<!-- Paste-ready draft. To use it: open this file on GitHub (or the issue that links it), select the rendered text from the title down, copy, and paste into a new Substack post. Review it, then publish or schedule. -->

# {{ name }}: {{ month }}
{% else %}
# {{ report }}

{# Links between reports. Joined with " · ", not "|", which the website reads as a table. #}
{% if previous %}[Previous report: {{ previous.date }}]({{ previous.page }}) · {% endif %}[All reports](./){% if next %} · [Next report: {{ next.date }}]({{ next.page }}){% endif +%}
{% endif %}

{# The intro. The newsletter's link goes to the report page, since a jump link inside an email doesn't work everywhere. #}
*The New York State Department of Labor regularly reports on Central New York businesses that are hiring, growing, closing, or laying people off. {% if full %}This page{% else %}This newsletter{% endif %} sorts the {{ date }} report by kind of news and shows what changed since the one before. New here? See [How this works]({% if full %}#how-this-works{% else %}{{ report_url }}#how-this-works{% endif %}).*
{% if survey_url %}

*Two minutes to help: [tell us what would make this more useful to you]({{ survey_url }}).*
{% endif %}


{{ on_this_page }}
{{ part("brief") }}
{{ part("calendar", heading="Timeline") }}
{% if not full %}
{{ part("promises") }}
{% else %}
{{ part("businesses", heading="By the numbers") }}
{% endif %}
{% call part("hiring") %}
*Businesses with jobs you can apply for now. Useful if you're looking for work.*
{% endcall %}
{% call part("events") %}
Dates and places are as the report gives them. Check with the business or organizer before you go. The state also keeps a [Central New York career fair directory](https://dol.ny.gov/central-ny-regional-career-fair-directory).
{% endcall %}
{% call part("later") %}
*Businesses that say they'll add jobs, but may not be taking applications yet. Useful if you're planning your next job.*
{% endcall %}
{% call part("openings") %}
*Stores, restaurants, offices, and plants that just opened, grew, or will open soon. Useful if you want somewhere new to go or sell to local businesses.*
{% endcall %}
{% call part("cutting") %}
*Businesses that are cutting jobs or closing for good. Useful if you work there, or if you want to hire people who did.*

Laid off or about to be? The state's [Rapid Response team](https://dol.ny.gov/rapid-response-help-workers-facing-layoffs) helps with unemployment, retraining, and finding work, and [Central New York's career centers](https://dol.ny.gov/nys-career-centers-central-new-york-p13cny-english), including CNY Works in Syracuse, are free. Larger layoffs show up first on the state's [WARN dashboard](https://dol.ny.gov/warn-dashboard).
{% endcall %}
{% call part("building") %}
*Buildings that are planned, approved, or being built. Useful if you work in construction or live nearby.*
{% endcall %}
{{ part("rest") }}
{% call part("dropped") %}
*Businesses in the last report that the state left out of this one. Most are old news.*
{% endcall %}
---

{% if not full %}
**About this newsletter.** CNY Business Watch is built and maintained for free by Quinn McHugh, an engineer in Syracuse. Quinn works hands-on with manufacturers and small businesses to find the bottlenecks slowing them down, connect systems that don't talk to each other, automate routine work, and build dashboards that show capacity and throughput as it happens, without hiring a VP of Operations. If your team is hiring, growing, or stretched thin, or you recruit for one that is, [learn more about Quinn's work](https://quinnmakesmaps.com) or [book a free 15-minute chat](https://cal.com/quinnm).

{% endif %}
## How this works

The New York State Department of Labor keeps a running list of Central New York businesses that are opening, growing, closing, or laying people off. We compare each report with the one before it, so you don't have to.

- **{{ tags.new }}**: not in the previous report.
- **{{ tags.updated }}**: a fact changed, such as a date, a job count, or a project's stage. The old value is crossed out.
- **{{ tags.dropped }}**: the state stopped listing it. That usually means it's old news, not that plans fell through.
- **{{ tags.listed }}**: in the previous report too, with no change.

{{ warn_note }} CNY Business Watch is independent. It is not affiliated with or endorsed by the Department of Labor.

Every item comes from the New York State Department of Labor's report on Central New York businesses. Past reports, every chart, and a searchable list of every business are at {{ site_url }}.

{% if full %}
You can [search, filter, and sort every business in this report]({{ table }}) or see [the state's original PDF]({{ pdf_url }}).
{% else %}
You can [search every business in this report]({{ table }}), read [the full report]({{ report_url }}), or see [the state's original PDF]({{ pdf_url }}).
{% endif %}
{% if models %}

*The short summaries were drafted by an AI model ({{ models }}) from the report's figures and checked automatically; the lists come straight from the report.*
{% endif %}
{% if survey_url %}

What would make this more useful to you? [Tell us in one question]({{ survey_url }}).
{% endif %}
