{#
  Outside pages the home and About pages link to, in one place.
  Use them in a template with: {% import "links.md" as links %} ... {{ links.claude }}
#}
{# The Department of Labor's page for the report, where each new report replaces the last. #}
{% set dol_report = "https://dol.ny.gov/statistics-central-ny-expansions-contractions-and-labor-disputes" %}
{# The state's Central New York page, where its latest report and other local job data are posted. #}
{% set dol_region = "https://dol.ny.gov/labor-statistics-central-new-york-region" %}
{# Anthropic's page about Claude, the AI model the site was built with. #}
{% set claude = "https://www.anthropic.com/claude" %}
{# spaCy's home page: the grammar tool the parser uses. #}
{% set spacy = "https://spacy.io/" %}
{# A plain explainer of what a feed (RSS) is and how to follow one. #}
{% set feeds = "https://aboutfeeds.com/" %}
{# GitHub's guide to creating a free account, needed to report a mistake. #}
{% set github_signup = "https://docs.github.com/en/get-started/start-your-journey/creating-an-account-on-github" %}
