{#
  The end of the newsletter and of each report page: sources, links, and the AI note.

  Values filled in by cbw/newsletter/render.py:
    full        true for the website's report page, false for the newsletter
    pitch       the note on who makes it, or "" (newsletter.toml, [pitch] bottom). The website's
                footer carries it instead, so the report page leaves it out.
    footer      the sources note (newsletter.toml, footer)
    table       link to the searchable table of this report
    report_url  link to the full report on the website
    pdf_url     link to the state's PDF
    models      the AI models that wrote summaries, joined by commas, or ""
    survey      the survey line, or "" (newsletter.toml, [survey] bottom)
    subscribe   the subscribe line, or "" (newsletter.toml, subscribe_line)
#}
---

{% if pitch and not full %}
{{ pitch }}

{% endif %}
{{ footer }}

{% if full %}
You can [search, filter, and sort every business in this report]({{ table }}) or see [the state's original PDF]({{ pdf_url }}).
{% else %}
You can [search every business in this report]({{ table }}), read [the full report]({{ report_url }}), or see [the state's original PDF]({{ pdf_url }}).
{% endif %}
{% if models %}

*The short summaries were drafted by an AI model ({{ models }}) from the report's figures and checked automatically; the lists come straight from the report.*
{% endif %}
{% if survey %}

{{ survey }}
{% endif %}
{% if subscribe %}

{{ subscribe }}
{% endif %}
