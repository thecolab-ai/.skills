---
name: au-livestock-exports
description: "Look up Australian live livestock exports by month, calendar or financial year, destination country, state, load port, species, mode and end use. Returns head counts and the DAFF workbook date. Excludes meat exports, prices and individual shipments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Department of Agriculture, Fisheries and Forestry"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.agriculture.gov.au/export/controlled-goods/live-animals/live-animal-export-statistics/livestock-exports-by-market"
  thecolab.allowed_domains: "www.agriculture.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian livestock exports by market

Run from the skill folder. Get head counts for the last month in the
workbook, or select a calendar month or year with `--period`. For July
through June use the workbook's `--financial-year` label instead.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --period 2026-11 --port Darwin --country Indonesia
python3 scripts/cli.py --period 2025 --species cattle --page 2 --json
python3 scripts/cli.py --financial-year 2025-26 --species alpaca --json
```

- Combine exact filters (case, accents and quotes ignored, dashes treated as spaces) for `--state` (e.g. WA),
  `--port`, `--country`, `--mode` (Air or Sea), `--species` and
  `--end-use` (e.g. Feeder). Copy labels as published, including separate
  destination entries such as Sabah. Singular alpaca, camel, goat and
  llama also match the plural labels. An unmatched filter is an error.
- Report `meta.total_head` across **all** matching rows once. The unit is
  animals. Pages contain up to 20 rows in file order. Follow `next_page`
  until null. The default month applies before filtering. Absence of a row
  does not establish zero exports.
- Include the period, workbook as-of date, source and UTC retrieval time.
  Months are calendar labels. Financial year labels run July to June.
  Flag `partial_period` for incomplete periods and `stale` for older files.
  Figures derive from permits and health certificates at departure and may
  change. Rows group exports and do not identify shipments.

Credit the Department of Agriculture, Fisheries and Forestry,
[All Livestock Exports](https://www.agriculture.gov.au/export/controlled-goods/live-animals/live-animal-export-statistics/livestock-exports-by-market).
[Copyright](https://www.agriculture.gov.au/about/copyright) applies
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) to department
material unless otherwise stated. Exclusions include logos and third-party
content. Indicate changes. See [source notes](references/source-notes.md).

Warnings name omitted rows. With `meta.partial`, row counts cover readable records only. If an omission could affect the selection, `total_head` is null and the total is unknown.
