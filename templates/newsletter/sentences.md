{#
  The newsletter's fixed sentences and headings, one macro each. The newsletter and each report page
  (site/reports/) use them; cbw/newsletter/ fills in the values. Each macro is one line of output:
  keep the text between {% macro %} and {% endmacro %} on one line, or the output gains line breaks.
  Section titles live in newsletter.toml. The intro, the end, and the notes under each section's heading are
  in layout.md.
#}

{# ---- "In 60 seconds" (cbw/newsletter/digest.py, brief_section) ---- #}
{% macro brief_heading() %}## In 60 seconds{% endmacro %}
{# The label on a bullet for a business no section lists; it's in "Other news". #}
{% macro other_label() %}Other news{% endmacro %}
{% macro what_changed(counts) %}- **What changed:** {{ counts }}{% endmacro %}
{#
  The counts since the last report. new, updated, and dropped are numbers; tags names each status
  with its mark ("🆕 New"). since is the previous report's date.
#}
{% macro is_are(n) %}{{ "is" if n == 1 else "are" }}{% endmacro %}
{% macro counts(since, new, updated, dropped, tags) %}Since the state's report of {{ since }}, {{ new }} {{ "business" if new == 1 else "businesses" }} {{ is_are(new) }} **{{ tags.new }}**, {{ updated }} {{ is_are(updated) }} **{{ tags.updated }}**, and {{ dropped }} {{ is_are(dropped) }} **{{ tags.dropped }}**.{% endmacro %}
{% macro missing_reports(since, until) %}We're missing the reports between {{ since }} and {{ until }}, so these changes may have built up over several reports.{% endmacro %}

{# ---- A business's line (cbw/newsletter/digest.py) ---- #}
{#
  The line right under a business that may be old news. passed: its promised date, when that passed
  ([promises] grace_days), or "". since: the report it has been unchanged since, when that is longer
  than [promises] stale_days ago, or "". At least one is set.
#}
{% macro warning(passed, since) %}*⚠ {% if passed %}Was expected {{ passed }}.{% endif %}{% if passed and since %} {% endif %}{% if since %}Unchanged since the report of {{ since }}.{% endif %}*{% endmacro %}
{#
  After a name in a line of names: its town, and for a business unchanged longer than [promises]
  stale_days the date since, as " (Syracuse, ⚠ unchanged since December 19, 2024)". Either may be "".
  Starts with a space.
#}
{% macro place_and_since(place, since) %}{% if place or since %} ({{ place }}{% if place and since %}, {% endif %}{% if since %}⚠ unchanged since {{ since }}{% endif %}){% endif %}{% endmacro %}
{% macro reason(phrase) %}Reason given: {{ phrase }}.{% endmacro %}
{% macro expected(when) %}Expected {{ when }}.{% endmacro %}
{% macro next_step(step) %}Next step: {{ step }}{% endmacro %}
{# After a quote that isn't DOL's whole paragraph. Starts with a space. #}
{% macro full_entry_link(name, url) %} [Read the full entry on {{ name }}]({{ url }}){% endmacro %}
{# When a list was cut: how many more the full report has. #}
{% macro more_line(hidden, url) %}- And {{ hidden }} more in [the full report]({{ url }}).{% endmacro %}

{# ---- Wording-only changes ("In 60 seconds") and "Off the list" (cbw/newsletter/digest.py) ---- #}
{#
  How many businesses changed only their wording. full is true on the website's report page, whose quotes
  mark the changed words; report_url links the newsletter to that page.
#}
{% macro wording_only(n, full, report_url) %}*{{ n }} more {{ "business" if n == 1 else "businesses" }} had wording changes only. {% if full %}Their quotes in this report mark every word that changed.{% else %}[The full report]({{ report_url }}) marks every word that changed.{% endif %}*{% endmacro %}
{# Under the "Never confirmed" label in "Off the list". Leave the macro empty for no line. #}
{% macro dropped_note() %}The last report still listed these as not yet done.{% endmacro %}
{# Businesses that left the report, in two groups. #}
{% macro never_confirmed() %}❓ Never confirmed{% endmacro %}
{% macro happened() %}🗄️ Happened, or old news{% endmacro %}
{#
  One business that left: stage is its last stage in lowercase ("" for none), due its expected date or "",
  successor the business now mentioning it, or "".
#}
{% macro dropped(stage, due, successor) %}{% if stage %}Last listed as {{ stage }}{% if due %}, expected {{ due }}{% endif %}.{% else %}No stage given.{% endif %}{% if successor %} Now mentioned under **{{ successor }}**.{% endif %}{% endmacro %}
{# The names of businesses that left, on one line, with how many more the full report lists. #}
{% macro dropped_names(title, names, hidden, url) %}**{{ title }}:** {{ names }}{% if hidden > 0 %}, and {{ hidden }} more in [the full report]({{ url }}){% endif %}.{% endmacro %}

{# ---- "Other news" (cbw/newsletter/digest.py, rest_section) ---- #}
{% macro rest_heading() %}## Other news{% endmacro %}
{% macro rest_intro() %}Current entries that fit none of the sections above. Older news the report still carries is in the searchable table.{% endmacro %}

{# ---- "Coming up" (cbw/newsletter/sections.py, promises_section) ---- #}
{% macro coming_up() %}## Coming up{% endmacro %}
{% macro upcoming_intro(months) %}Expected in the next {{ months }} months:{% endmacro %}
{# when: the date as the report gives it; who: the business's name and town; mark: what the date marks, lowercase. #}
{% macro upcoming(when, who, mark) %}- {{ when[:1] | upper }}{{ when[1:] }}: {{ who }}, {{ mark }}.{% endmacro %}
{% macro overdue_intro() %}Promised dates that have passed, with no update in the report yet. These are worth asking about:{% endmacro %}
{# since: the first report that listed it, when more than one report has, or "". #}
{% macro overdue(who, when, since) %}- {{ who }}: was expected {{ when }}{% if since %}; it has been listed since {{ since }}{% endif %}.{% endmacro %}

{# ---- Job fairs and other events (cbw/newsletter/sections.py, events_section) ---- #}
{#
  text: the event's sentences; name: the business, added when the sentences don't name it;
  when: the date as given, or "" when there is none; held: whether it already happened.
#}
{% macro event(text, name, when, held) %}- **{% if when %}{{ when[:1] | upper }}{{ when[1:] }}**{% if held %} (held){% endif %}{% else %}Date not given:**{% endif %}{% if when %}:{% endif %} {{ text }}{% if name %} (listed under **{{ name }}**){% endif %}{% endmacro %}

{# ---- The calendar image (cbw/newsletter/timeline.py) ---- #}
{% macro later_than(date) %}**Later than {{ date }}:**{% endmacro %}
