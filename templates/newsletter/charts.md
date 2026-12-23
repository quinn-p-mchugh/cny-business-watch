{#
  Charts in the newsletter, as images, and the list of extra charts for the draft issue.
  The website's report page shows the interactive charts instead (templates/chart/embed.html).
  Filled in by cbw/newsletter/render.py.
#}

{#
  One chart as an image. title: the chart's title, or "" to leave out the bold title line (a heading
  names it instead); alt: the image's alt text; image: its address; page: the interactive chart's address.
#}
{% macro chart(title, alt, image, page) %}
{% if title %}
**{{ title }}.**

{% endif %}
![{{ alt }}]({{ image }})

*[Open the interactive chart]({{ page }}) to see the businesses behind each bar.*
{% endmacro %}

{# The short alt text of a chart in the newsletter: the items are listed in the sections below it. #}
{% macro newsletter_alt(title, first_sentence) %}{{ title }}. {{ first_sentence }}. The same items are listed in the sections below.{% endmacro %}

{# Every chart the draft leaves out, ready to paste in. charts: .title, .name, .audience, .alt, .image, .page #}
{% macro gallery(charts) %}
## More charts you can add

Copy a chart's image into the post. To make one permanent, place it in the newsletter in `templates/newsletter/layout.md`, as the calendar is. When you paste an image into Substack, set its alt text to the line given.

{% for c in charts %}
### {{ c.title }}

Name: `{{ c.name }}` · Mainly for: {{ c.audience }}

{{ chart(c.title, c.alt, c.image, c.page) }}
Alt text: {{ c.alt }}

{% endfor %}
{% endmacro %}
