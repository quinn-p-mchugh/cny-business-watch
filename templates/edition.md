{#
  One report's page, docs/editions/<date>.md.

  Values filled in by cbw/site.py:
    title    the page's title ("Report of December 14, 2026")
    report   the report, in Markdown (cbw/newsletter, with the full report's settings)
    extras   Markdown added after the report, such as the charts, or ""
#}
---
title: "{{ title }}"
---

{{ report }}

{{ extras }}
[All reports](../#every-report)
