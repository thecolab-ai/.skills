---
name: act-parliament-sittings
description: "Look up Australian Capital Territory Legislative Assembly sitting weeks and hearings in its published calendar by month. Returns Canberra date ranges, including single days. Excludes attendance, meeting times and unscheduled changes."
license: MIT
compatibility: "Requires Python 3.10+, Canberra time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "government"
  thecolab.source_owner: "ACT Legislative Assembly"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.parliament.act.gov.au/parliamentary-business/calendar"
  thecolab.allowed_domains: "www.parliament.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT sitting calendar

From the repository root, read the [Assembly calendar](https://www.parliament.act.gov.au/parliamentary-business/calendar)
and its linked ICS file. Allow at least 20 seconds between requests under
[robots.txt](https://www.parliament.act.gov.au/robots.txt). The command
waits between the page and file. Also space successive runs.

```bash
python3 skills/act-parliament-sittings/scripts/cli.py --json
python3 skills/act-parliament-sittings/scripts/cli.py --month 12
```

Omit the month for the whole published calendar. Use a number from 1 to 12
to find events overlapping that month of the listed year. Always include
the year. Dates are inclusive in Canberra (AEST or AEDT). The ICS file
also lists hearings. Preserve each summary and description, including
community days. Do not count hearings as chamber sittings or infer start
times, actual attendance or that every day in a range has a meeting.

Report the index and file URLs, publication date, UTC retrieval time, match
count, total events and any warnings or skipped events. A calendar can
change. A month with no matches in a populated calendar exits 2, or 6 if coverage is incomplete.
See [source notes](references/source-notes.md).

Credit © ACT Legislative Assembly. Its
[reuse policy](https://www.parliament.act.gov.au/function/footer/reuse-policy)
allows sharing unaltered Assembly material with attribution for
non-commercial purposes under [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/).
Third-party material and branding may have separate restrictions.
Link to the original for redistribution.

An empty week list or event file cannot confirm a schedule. It exits 6.
