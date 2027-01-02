---
name: darwin-river-dam
description: "Look up Darwin River Dam storage in the Northern Territory, Australia, as a dated percentage of capacity from Power and Water. Returns the latest published or a historical day, including conflicts. No forecasts, spill or flood status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Power and Water Corporation"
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
  thecolab.source_url: "https://www.powerwater.com.au/about/what-we-do/water-supply/darwin-water-supply/darwin-river-dam"
  thecolab.allowed_domains: "www.powerwater.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Darwin River Dam storage

Use the [Power and Water chart](https://www.powerwater.com.au/about/what-we-do/water-supply/darwin-water-supply/darwin-river-dam)
to retrieve the latest published day or one historical date. Include source alerts
with every answer. Live storage, spillage, flooding and safety remain unknown.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --date 2025-12-23 --json
python3 scripts/cli.py --date 2024-07-01 --json
```

The unit is percent of capacity. Preserve values over 100. Dates are interpreted
in Darwin ACST (UTC+09:30 year-round). No observation time is supplied. Days
can be missing or duplicated. If values conflict, give all published percentages
and say the level is unknown. Never select one or fill gaps.

JSON has one result with the date, `capacity_percent`, a conflict flag and
original percentage strings. Capacity is null on conflict or when another
entry for that date was unreadable (`incomplete` is true). In either case
report the readable entries and say capacity is unknown. Metadata gives source, retrieval
in UTC, alert text, earliest and latest chart dates, total and matched reading
counts and number of distinct dates. The default lookup includes
`meta.previous_years` for the same calendar date in the preceding two years
where supplied. Keep each date with its own readings. Both chart series
arrive in a single page. If `meta.skipped_count` is present, give the count
and names from `meta.skipped`. Dates and totals then cover usable readings only.
Paging completeness does not establish uninterrupted coverage.

Bad or unlisted dates exit 2, access limits 4, network failures 5 and changed
data 6. A missing date with unreadable readings exits 6 because coverage
is uncertain. The CLI warns when the latest reading is over two local calendar
days old. Historical lookups use the supplied date. See [source notes](references/source-notes.md).

[Power and Water copyright](https://www.powerwater.com.au/disclaimer) limits
use to private purposes such as research, personal or non-commercial use.
Copying, distributing, modifying, storing or transmitting content requires
express written consent.

Power and Water’s robots.txt excludes administration, design and development paths and permits the dam page.
