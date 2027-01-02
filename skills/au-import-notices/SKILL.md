---
name: au-import-notices
description: "Search Australian DAFF import industry advice notices by title, notice number or year from 2021. Find dated biosecurity, cargo inspection, treatment and import changes with official links. Excludes permit decisions and the separate system outage feed."
license: MIT
compatibility: "Requires Python 3.10+ , Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Department of Agriculture, Fisheries and Forestry"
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
  thecolab.source_url: "https://www.agriculture.gov.au/biosecurity-trade/import/industry-advice"
  thecolab.allowed_domains: "www.agriculture.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian import industry notices

Run from the skill folder. The default year is the current Canberra
calendar year (Australia/Sydney including daylight saving). A full notice
number chooses its own year. Annual indexes from 2021 are supported.
In January, if the current
index returns HTTP 404, only a default-year lookup falls back to the
previous archive. Quote the returned archive year and coverage warning.

```bash
python3 scripts/cli.py --year 2026 --search BMSB --limit 2 --json
python3 scripts/cli.py --year 2026 --search BMSB --limit 2 --offset 2
python3 scripts/cli.py --number 207-2025 --json
```

Search matches a case-insensitive title fragment. Use a full number including the year. Leading zeros are optional and
copied dash variants are accepted. Quote the listed date, title, number and official
link. A null link means no verified link. Preserve update references in
the title. Flag date-year conflicts without correcting them. Where a date
only prints day and month, quote `printed_date` and identify the year from
the index (`year_from_index`).

- `meta.listed` counts index rows and `total` counts matches. Follow
  `next_offset` with the same filters until `paging_complete`. Limit is
  1–100, default 20. The page is fetched again each time.
- `partial` flags a subset of matches or gaps in the annual numbering.
  It also flags unreadable rows (`skipped_count` and `skipped`) and
  unexpected links (`invalid_links`). Matches count readable rows only.
  Missing numbers do not establish that notices were issued or withdrawn.
- Publication dates are not effective dates. Do not infer current import
  conditions from an index entry. System outage notices now have a separate
  feed. See [source notes](references/source-notes.md).

Credit Department of Agriculture, Fisheries and Forestry, archive year,
[Import industry advice notices](https://www.agriculture.gov.au/biosecurity-trade/import/industry-advice).
The [copyright terms](https://www.agriculture.gov.au/about/copyright) specify
CC BY 4.0 for department material unless otherwise stated. Third-party
material may require permission. Identify filtered extracts.

If a filter finds no match and any records were skipped, the command exits 6.
An unmatched filter in a readable index exits 2. A complete header-only current index in January with matching update dates exits 0. No notices are listed and requirements remain unknown. Other empty annual tables exit 6.
