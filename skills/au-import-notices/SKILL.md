---
name: au-import-notices
description: "Search Australian DAFF import industry advice notices by title, notice number or year from 2025. Find dated biosecurity, cargo inspection, treatment and import changes with official links. Excludes permit decisions and the separate system outage feed."
license: MIT
compatibility: "Requires Python 3.10+ , Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.category: "agriculture"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.agriculture.gov.au/biosecurity-trade/import/industry-advice"
  thecolab.allowed_domains: "www.agriculture.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian import industry notices

Run from the skill folder. The default year is the current Canberra
calendar year (Australia/Sydney including daylight saving). A full notice
number chooses its own year. Annual indexes from 2025 are supported.

```bash
python3 scripts/cli.py --year 2026 --search BMSB --limit 2 --json
python3 scripts/cli.py --year 2026 --search BMSB --limit 2 --offset 2
python3 scripts/cli.py --number 207-2025 --json
```

Search matches a case-insensitive title fragment. Use the exact number
including leading zeros. Quote the listed date, title, number and official
link. A null link means the index has none. Preserve update references in
the title. Flag date-year conflicts without correcting them.

- `meta.listed` counts index rows and `total` counts matches. Follow
  `next_offset` with the same filters until `paging_complete`. Limit is
  1–100, default 20. The page is fetched again each time.
- `partial` flags a subset of matches or gaps in the annual numbering.
  Missing numbers do not establish that notices were issued or withdrawn.
- Publication dates are not effective dates. Do not infer current import
  conditions from an index entry. System outage notices now have a separate
  feed. See [source notes](references/source-notes.md).

Credit Department of Agriculture, Fisheries and Forestry, archive year,
[Import industry advice notices](https://www.agriculture.gov.au/biosecurity-trade/import/industry-advice).
The [copyright terms](https://www.agriculture.gov.au/about/copyright) specify
CC BY 4.0 for department material unless otherwise stated. Third-party
material may require permission. Identify filtered extracts.
