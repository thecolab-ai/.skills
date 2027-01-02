---
name: nsw-drought-indicator
description: "Check month-end drought percentages for New South Wales, Australia or a Local Land Services region. Read the latest State Seasonal Update tables for Combined Drought Indicator categories and the preceding month. Excludes forecasts, farm-level conditions and assistance eligibility."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "farming"
  thecolab.source_owner: "NSW Department of Primary Industries and Regional Development"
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
  thecolab.source_url: "https://www.dpird.nsw.gov.au/climate_applications/state-seasonal-update/monthly-indicators/seasonal-conditions-and-drought-assessment/combined-drought-indicator-cdi"
  thecolab.allowed_domains: "www.dpird.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW Combined Drought Indicator

Read the monthly table in the [State Seasonal Update](https://www.dpird.nsw.gov.au/climate_applications/state-seasonal-update).
Run from this skill’s directory.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --region Riverina
python3 scripts/cli.py --region "Greater Sydney" --json
```

Omit `--region` for the published NSW table. The Local Land Services
regions are Central Tablelands, Central West, Greater Sydney, Hunter,
Murray, North Coast, Northern Tablelands, North West, Riverina, South East
and Western. Quote names containing spaces. Hyphenated names and the suffixes
“LLS” and “Local Land Services” also work. “New South Wales” and
“statewide” select the NSW table.

Report each figure as a percentage of the specified area, with the
source category and column label. The regional tables split Drought
Affected into Weakening and Intensifying. The statewide table combines
them. These are area shares, not percentages of farms. Local conditions
can differ and the indicator can lag changes on the ground.

Give the report month and both column labels. Keep month-only labels at
that precision. Report all warnings and any partial result.
Include `meta.skipped_count` and `meta.skipped` for unverifiable rows. Unknown
values are null. Do not adjust the source values to total 100% or mix
them with the daily chart data, which can differ. Include the table
link and UTC retrieval time. See [source notes](references/source-notes.md).

© State of New South Wales. For current information go to [www.nsw.gov.au](https://www.nsw.gov.au/).
The [NSW copyright notice](https://www.nsw.gov.au/copyright) provides
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except for
specified material including protected symbols, logos and third-party
content. This skill extracts and reformats DPIRD’s monthly tables.
