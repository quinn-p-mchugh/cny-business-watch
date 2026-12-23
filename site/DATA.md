---
title: Data fields
---

# Data fields

Every value is pulled from the wording of NYS DOL's *Central New York Expansions, Contractions and Labor Disputes* report. None are official statistics. Check the original PDF before relying on one.

## `data/reports/<report>.json`

One file per report. The report id is the "Latest update on" date, with `-2`, `-3`, and so on for same-day reissues.

Types are JSON types. A missing value is always `null`, never `""` or `0`; a list with nothing in it is `[]`. Dates are ISO strings, such as `2026-11-23`.

| Field | Type | Meaning |
|---|---|---|
| `report_id` | string | File name, usually the update date, such as `2026-11-23` |
| `report_date` | string | The "Latest update on" date (ISO) |
| `report_month` | string | Report label, such as `November 2026` |
| `pages` | integer | Pages in the PDF |
| `labor_disputes_note` | string or null | Text under Labor Disputes that names no business, such as `None to report.` |
| `warnings` | list of strings | Parser warnings |
| `entries` | list of entries | The entries, in reading order (below) |

### Entry fields

| Field | Type | Meaning |
|---|---|---|
| `key` | string | Matching key from the name as printed, such as `TRADER JOE`. Repeated names get ` #2`. Name corrections never change it, so matching and profile addresses stay stable. |
| `business_id` | string or null | The business's id across every report, such as `trader-joe`. It is the address of the business's page (`site/businesses/trader-joe.html`) and stays the same when the business is renamed or moved to another section. It is made from the name the first time the business is listed, with `-2` and so on for a second business of that name. `null` only in a report held back from publishing. |
| `business` | string | Business name to show: as printed, unless `config/names.toml` corrects it |
| `name_as_printed` | string | Business name exactly as the report prints it |
| `section` | string | `expansions`, `layoffs`, or `labor_disputes` |
| `text` | string | The whole entry, with quotes straightened |
| `county` | string or null | First of the five counties named |
| `town` | string or null | Town, village, city, or hamlet named with that county |
| `addresses` | list of strings | Street addresses as printed |
| `category` | string | Industry, from `config/categories.toml`; `Other` when nothing matches |
| `expected_date` | string or null | The promised date to watch, picked from `dates`: the first promise still ahead of the report's date. When all have passed, the last one in the entry's first sentence, which names what the entry is about, else the last one. Last day of its period (ISO): "spring 2027" is `2027-06-20`, "by 2025" is `2025-12-31` |
| `expected_when` | string or null | That promise as printed, such as `spring 2027` |
| `event_date` | string or null | Last day of the first month-and-year date in the entry, past or future (ISO): "laid off on May 8, 2025" is `2025-05-08` |
| `event_when` | string or null | That date as printed |
| `dates` | list of dates | Every date in the entry, in reading order (below) |
| `facts` | list of facts | Every number in the entry (below) |
| `stage` | string or null | What is happening, from `config/events.toml`: `proposed`, `planned`, `approved`, `under_construction`, `opening_soon`, `opened`, `completed`, `acquired`, `funded`, `expanding`, `hiring`, `closing`, `closed`, or `laid_off` |
| `reason` | string or null | The reason given, from "due to", "because of", and similar words, such as `due to recent tariffs` |
| `reason_theme` | string or null | The reason's broad theme, such as `Tariffs and trade` |
| `workers_affected` | integer or null | Layoff entries only: the first jobs-lost figure, else the first count of current staff |
| `warn_notice` | boolean | `true` if the entry mentions a WARN notice (New York's advance notice of large layoffs and closings) |
| `union` | string or null | Union named, such as `Teamsters Local 1149` |
| `stale_flags` | list of strings | Sentences that promise something by a date before the report's date |
| `low_confidence` | boolean | `true` when no business name was found |

### Date fields

| Field | Type | Meaning |
|---|---|---|
| `kind` | string | `promise` when the sentence says something will happen by then, else `stated`. Future wording such as "will", "plans to", or "would" must come before the date, or the date must open the sentence with that wording later in the same clause ("By June 2027, about 3,000 construction workers will be on site"). Reported speech such as "was announced" promises nothing. |
| `when` | string | The date as printed, such as `spring 2027` or `May 8, 2025`. A span is one date: `between March 31, 2027 and April 14, 2027` |
| `date` | string | Last day of the period (ISO): "spring 2027" is `2027-06-20`, "March 2025" is `2025-03-31`, "in 2030" is `2030-12-31`, "between March 9 and 23, 2025" is `2025-03-23` |
| `start` | string | First day the period could arrive (ISO): "spring 2027" is `2027-03-20`, "March 2025" is `2025-03-01`, "between March 9 and 23, 2025" is `2025-03-09`. The same as `date` for a full date or a year. |
| `sentence` | string | The sentence the date is in |

### Fact fields

| Field | Type | Meaning |
|---|---|---|
| `kind` | string | What the number is (below) |
| `value` | number or null | The number. Dollar amounts are in dollars: "$13 million" is `13000000`. `null` for vague amounts such as "hundreds of jobs". |
| `value_max` | number or null | Upper end of a range: "80 to 100 workers" has `value` 80 and `value_max` 100 |
| `qualifier` | string or null | Words before the number, such as `at least`, `about`, `up to`, `an additional` |
| `unit` | string or null | The counted noun's dictionary form (`worker`), or `USD`, or the quantity kind |
| `verb` | string or null | Dictionary form of the verb governing the number (`hire`, `lay`, `employ`) |
| `phrase` | string | The words as printed, such as `at least 20 new jobs` |
| `sentence` | string | The sentence the number is in |

### Fact kinds

| Kind | Example |
|---|---|
| `jobs_new` | "will add 400 new jobs", "will hire 80 to 100 workers", "will employ 35 employees" (for an opening) |
| `jobs_lost` | "laid off 19 employees", "49 workers will be impacted", "transfer 180 of its jobs" |
| `jobs_retained` | "will retain 145 existing positions" |
| `jobs_existing` | "employs 50 workers", "operates with 10 staff members" |
| `jobs` | A jobs figure whose verb does not say which kind |
| `money` | "$13 million investment" |
| `wage` | "$17 to $35 an hour", "$70,000 a year" |
| `area_sqft` | "80,000-square-foot" |
| `feet` | "252,000 feet" (floor area or length; the report does not say) |
| `acres` | "120 acres" |
| `power_mw` | "140-megawatt" |
| `percent` | "15%" |
| `rooms`, `housing_units`, `locations`, `floors`, `contracts`, `durations` | Counts of hotel rooms, homes, stores or sites, floors, contracts or grants, and years or months |
| `other` | No rule matched. These are listed in each report under "Unclassified numbers". |

Street numbers, years, days of the month, times, route and union-local numbers, codes such as "5G", and numbers inside a business's name are not facts.

## `site/data/entries.csv`

One row per business ever listed, built from every report. Values come from the latest report the business appears in.

CSV has no types: every value is text. A missing value is an empty cell, and `in_latest` and `warn_notice` are `True` or `False`.

| Column | Meaning |
|---|---|
| `business_id`, `key`, `business`, `section`, `stage`, `category`, `town`, `county` | As above |
| `addresses` | Addresses separated by `; ` |
| `first_seen`, `last_seen` | First and last report ids with the entry |
| `in_latest` | Whether the newest report lists it |
| `reports` | How many reports list it |
| `workers_affected` | As above |
| `jobs_new` | Largest new-jobs figure stated (largest, not total, since entries often restate totals) |
| `expected_date`, `reason` | As above |
| `warn_notice`, `text` | As above |

## `site/businesses/<slug>.md`

One profile per business: its latest details and figures, then a timeline of every report it appeared in, with word-level changes. Entries whose business name changed between reports keep one profile. `index.md` in that folder lists them all.

## `data/graph.json`

```json
{"format": "node-link", "nodes": [...], "edges": [...]}
```

| Node `type` | `id` example | Extra fields |
|---|---|---|
| `business` | `business:byrne-dairy` | `label`, `profile`, `first_seen`, `last_seen` |
| `town` | `town:cicero` | `label` |
| `county` | `county:onondaga` | `label` |
| `category` | `category:manufacturing` | `label` |
| `union` | `union:teamsters-local-1149` | `label` |
| `report` | `report:2026-11-23` | `label`, `month` |

| Edge `type` | From, to | Extra fields |
|---|---|---|
| `located_in` | business to town (or to county when no town is named) | |
| `in_county` | town to county | |
| `in_category` | business to category | |
| `represented_by` | business to union | |
| `listed_in` | business to report | `section`, `workers_affected`, `jobs_new_max` |
