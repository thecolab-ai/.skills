---
name: nsw-murrumbidgee-flows
description: "Check WaterNSW Murrumbidgee regulated river flow by named reach or reach ID in New South Wales, Australia, including Wagga, Gundagai, Hay and Balranald. Returns the map’s ML/day rates and data dates. Excludes station heights, flood warnings, forecasts and watering permissions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "farming"
  thecolab.source_owner: "WaterNSW"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "1h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://waterinsights.waternsw.com.au/api/water-source/v2/11982/river-flow-rate"
  thecolab.allowed_domains: "waterinsights.waternsw.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Murrumbidgee reach flow rates

Run from the skill folder. Get the WaterInsights flow map entries for
this regulated river system or search by name or ID.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --reach Wagga
python3 scripts/cli.py --reach 400000610 --json
```

- A case-insensitive name fragment can match several reaches. Give
  both endpoints as printed. A reach is a river section. Use its
  full ID to distinguish it from neighbouring sections. All matching
  rows arrive together. `meta.total` counts all listed reaches.
  “Wagga Wagga”, “Forest Creek” and endpoint pairs such as
  “Gundagai–Wagga” work too. Some adjoining names differ in spelling.
- Report `meta.note` when `meta.partial` is set. `meta.skipped_count` and
  `meta.skipped` identify unreadable rows before filtering. The rates
  for these sections are unknown.
- Give the data date and rate in **megalitres per day** (ML/d) for
  each reach. Consecutive sections can share rates. Never sum them.
  No observation time, quality grade or individual gauge reading is
  supplied. Avoid inferring flood conditions, safe crossings, daily
  totals or available water.
- Include the [WaterInsights feed](https://waterinsights.waternsw.com.au/api/water-source/v2/11982/river-flow-rate),
  UTC retrieval time and any stale flags. The skill uses Sydney
  calendar dates to check age.

Always include © State of New South Wales through WaterNSW.
[Copyright](https://www.waternsw.com.au/copyright) permits reuse with
that notice. Obtain permission for modifying a document, charging
above cost for access, or including material in advertising or a
product for sale. Third-party material is excluded. See the
[disclaimer](https://www.waternsw.com.au/disclaimer) and
[source notes](references/source-notes.md).
