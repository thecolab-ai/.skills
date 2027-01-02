---
name: au-farm-prices
description: "Look up Australia's ABARES weekly farm commodity prices, including Eastern Young Cattle Indicator, lamb, wool, export wheat, barley, canola and Global Dairy Trade. Returns published weekly and annual comparisons. Excludes real-time quotes, forecasts and farmgate offers."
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
  thecolab.source_url: "https://www.agriculture.gov.au/abares/data/weekly-commodity-price-update"
  thecolab.allowed_domains: "www.agriculture.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian weekly commodity prices

Run from the skill folder. List all labels or filter locally by group
(`world`, `grain`, `livestock`, `dairy`) and case-insensitive label fragment.
Both filters apply together. Unknown groups and no matches are errors.

```bash
python3 scripts/cli.py prices --json
python3 scripts/cli.py prices --group livestock --indicator cattle
python3 scripts/cli.py prices --group grain --json
python3 scripts/cli.py prices --indicator "whole milk" --json
```

Report the full indicator, unit and `week_average` alongside the issue date
(`meta.latest_data`). The table includes world prices, Australian grain export
prices at specific ports, domestic livestock indicators and Global Dairy Trade.
Wool appears under `world`. For EYCI search for “Eastern Young Cattle”.

Keep Australian cents (Ac) distinct from dollars (A$) and US currencies.
For livestock, cwt denotes carcase weight and lwt live weight. Use the
published percentage changes. Keep stale observations labelled as historical.
The dairy series updates twice a month, so its previous value may be older
than a week. See [source notes](references/source-notes.md).

Credit Department of Agriculture, Fisheries and Forestry, issue year,
[ABARES Weekly commodity price update](https://www.agriculture.gov.au/abares/data/weekly-commodity-price-update).
The [copyright notice](https://www.agriculture.gov.au/about/copyright)
applies CC BY 4.0 to department material unless otherwise specified.
[Third-party data](https://www.agriculture.gov.au/abares/products/weekly_update/data-attribution)
remains subject to its owners' rights and may need separate permission.
