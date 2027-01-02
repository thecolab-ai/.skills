---
name: vic-council-by-elections
description: "Search the Victorian Electoral Commission timeline of local council by-elections and countbacks in Victoria, Australia by council, ward or year. Gives dates, event types and published links. Excludes general elections, winners and upcoming election schedules."
license: MIT
compatibility: "Requires Python 3.10+, system time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "government"
  thecolab.source_owner: "Victorian Electoral Commission"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.vec.vic.gov.au/results/council-election-results/council-by-elections-and-countbacks-timeline"
  thecolab.allowed_domains: "www.vec.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victorian council by-elections and countbacks

Read the [VEC historical timeline](https://www.vec.vic.gov.au/results/council-election-results/council-by-elections-and-countbacks-timeline).
Search the combined council and ward label by case-insensitive substring,
filter by published year or omit both to list all entries.

```bash
python3 skills/vic-council-by-elections/scripts/cli.py Lockwood --year 2026
python3 skills/vic-council-by-elections/scripts/cli.py "Briars Ward" --json
python3 skills/vic-council-by-elections/scripts/cli.py --year 2020 --json
```

Give the timeline date, event type, full council label and published link
for each match. Keep separate dates for the same ward. A link can cover
several events or point to an archived page. The lookup does not follow
links or verify winners, nomination dates, election outcomes or future
vacancies. An absent entry cannot establish that no vacancy occurred.

Include the page modification date, UTC retrieval time, source URL and
any warnings. Total counts events in the timeline and is unknown if a
whole year table is unreadable. Report skipped years and row positions.

© Victorian Electoral Commission. [VEC legal notice](https://www.vec.vic.gov.au/legal)
applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except
for images, photographs, videos, branding and third-party material. Keep
that credit and identify changes. Tables are filtered and dates converted
to ISO. See [source notes](references/source-notes.md).
