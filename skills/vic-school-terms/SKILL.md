---
name: vic-school-terms
description: "Look up government school term start and finish dates by year in Victoria, Australia, including the separate Term 1 student start. Excludes school-specific pupil-free days and private school calendars."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "education"
  thecolab.source_owner: "State Government of Victoria"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.vic.gov.au/school-term-dates-and-holidays-victoria"
  thecolab.allowed_domains: "www.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victorian government school terms

Run from the skill directory. Supply the calendar year explicitly.

```bash
python3 scripts/cli.py 2027 --json
python3 scripts/cli.py 2028
```

Return all four published terms in order. Dates are inclusive local calendar
dates in Australia/Melbourne (AEST or AEDT). For a student returning in Term 1,
quote `student_start` alongside the official term `start`. The table gives no
separate student date for the other terms. It cannot confirm attendance on a
particular day, local closures, holidays or exam dates.

The [Department of Education calendar](https://www.vic.gov.au/school-term-dates-and-holidays-victoria)
has one page of annual tables. The command ignores relative labels like “Right
now”. Cite the year and source. `meta.latest_data` is the page update timestamp
with its published offset. A table for a named year is a dated schedule, even
if the page was updated years earlier. Retrieval time is UTC. An unavailable
year gives an error listing table years. Missing or inconsistent rows fail the
whole lookup.

[Reuse terms](https://www.vic.gov.au/copyright) are
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except for images,
branding and third-party material. © Copyright State Government of Victoria.
The fixture is an excerpt and the CLI reformats dates.

See [source notes](references/source-notes.md) for parsing, tests and errors.
