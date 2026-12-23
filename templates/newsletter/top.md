{#
  The top of the newsletter and of each report page (site/editions/), down to the first section.

  Values filled in by cbw/newsletter/render.py:
    full       true for the website's report page, false for the newsletter
    name       the newsletter's name (newsletter.toml)
    month      the report's month, such as "December 2026"
    report     the report page's title ("Report of December 14, 2026")
    previous   the previous report: .date, .page; or none
    next       the next report: .date, .page; or none
    tagline    the line under the title (newsletter.toml)
    date       the report's date, written out
    survey     the survey line, or "" (newsletter.toml, [survey])
    pitch      the note on who makes it, or "" (newsletter.toml, [pitch] top)
#}
{% if not full %}
<!-- Paste-ready draft. To use it: open this file on GitHub (or the issue that links it), select the rendered text from the title down, copy, and paste into a new Substack post. Review it, then publish or schedule. -->

# {{ name }}: {{ month }}
{% else %}
# {{ report }}

{# Links between reports. Joined with " · ", not "|", which the website reads as a table. #}
{% if previous %}[Previous report: {{ previous.date }}]({{ previous.page }}) · {% endif %}[All reports](../#every-report){% if next %} · [Next report: {{ next.date }}]({{ next.page }}){% endif +%}
{% endif %}

*{{ tagline }} This covers the state's report of {{ date }}.*
{% if survey %}

{{ survey }}
{% endif %}
{% if pitch %}

{{ pitch }}
{% endif %}
