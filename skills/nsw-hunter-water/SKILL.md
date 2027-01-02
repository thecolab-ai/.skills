---
name: nsw-hunter-water
description: "Check Hunter Water's current dam and sandbed storage levels in the Lower Hunter, New South Wales, Australia. Includes the combined total, ML, percent full and published week, month and year comparisons. Excludes water restrictions, outages and forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Hunter Water Corporation"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://api-waterstorage.hunterwater.com.au/api/samples"
  thecolab.allowed_domains: "api-waterstorage.hunterwater.com.au,waterstorage.hunterwater.com.au,www.hunterwater.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Lower Hunter water storage

Run from the skill folder with Python 3.10+ and Australia/Sydney time zone data.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --name "Anna Bay" --json
```

One request reads [Hunter Water's dashboard feed](https://api-waterstorage.hunterwater.com.au/api/samples).
Omit `--name` for all five rows or use the full name, ignoring case.

- `Total` is Hunter Water's reported combined storage. It includes both dams
  and both sandbeds. Do not add it to the other rows.
- `Chichester` and `Grahamstown` are dams.
- `Anna Bay` and `Tomago` are sandbeds.

Report storage and maximum capacity in megalitres (ML) and percent full.
Keep the publisher's `current`, `last_week`, `last_month` and `last_year`
periods separate. The feed gives no exact comparison dates. Quote
`meta.latest_data` (feed update), `updated_local` (NSW AEST or AEDT),
`retrieved_at` (UTC) and the [dashboard](https://waterstorage.hunterwater.com.au/).
The publisher aims for daily updates subject to connectivity and quality
checks. Readings older than 48 hours fail. Storage percentages alone cannot
establish operating targets, restrictions, water quality or forecasts.

Include **© Hunter Water Corporation** on all uses. The [copyright and disclaimer](https://www.hunterwater.com.au/copyright-and-disclaimer)
allows reuse with that notice. Written permission is required for changes,
charging above cost for access, advertising or inclusion in a product for
sale. Third-party material is excluded. See [source notes](references/source-notes.md).
