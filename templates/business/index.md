{#
  The plain-text list of every business page, site/businesses/index.md. llms.txt links to it on GitHub;
  the site shows the searchable table (templates/table/businesses.html) at this address instead.

  Values filled in by cbw/knowledge.py:
    count       how many businesses
    latest      the latest report's date, written out
    businesses  each one, by title: .title, .slug, .last_listed (written out, or "" when still listed)
#}
---
title: "Business profiles"
---

# Business profiles

Every business the reports have listed, {{ count }} in all. Each page tells what the reports say about it and how that changed from one report to the next. Businesses no longer in the latest report ({{ latest }}) show when they were last listed.

{% for b in businesses %}
- [{{ b.title }}]({{ b.slug }}.html){% if b.last_listed %} (last listed {{ b.last_listed }}){% endif +%}
{% endfor %}

[Back to the home page](../)
