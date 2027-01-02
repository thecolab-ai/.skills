---
name: ballarat-parking-meters
description: "Find parking meter locations and payment labels in Ballarat, Victoria, Australia by meter code, ID, payment type or map area. Shows the City of Ballarat inventory. Excludes parking fees, occupancy, working order and transactions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "ballarat"
  thecolab.category: "transport"
  thecolab.source_owner: "City of Ballarat"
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
  thecolab.source_url: "https://data.ballarat.vic.gov.au/explore/dataset/realtime1/"
  thecolab.allowed_domains: "data.ballarat.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ballarat Parking Meters

Search [City of Ballarat Parking Meters](https://data.ballarat.vic.gov.au/explore/dataset/realtime1/)
from this directory. The inventory records meter installations. It cannot
establish working order, prices, parking rules or available spaces.

```bash
python3 scripts/cli.py --meter DV01 --json
python3 scripts/cli.py --payment 'Coin and/or Tap' --json
python3 scripts/cli.py --bbox 143.854,-37.563,143.856,-37.561 --format geojson
```

- Omit filters for the full listing. Filters combine. Meter name or ID
  and payment label match exactly, ignoring case. Preserve leading zeros.
  Quote the payment field verbatim. “Coin and/or Tap” leaves acceptance
  of either method individually uncertain. Null means unknown.
- The bounding box uses min longitude, min latitude, max longitude, max
  latitude in WGS84 decimal degrees. Local filtering includes points on
  the boundary. GeoJSON returns Points in longitude, latitude order.
- Give name, ID, coordinates, payment label, source URL, UTC retrieval
  time and dataset modification time (`latest_data`). Report `returned`
  out of `total` rows. For partial results give `skipped_count` and
  one-based `skipped_positions`, register-wide `unknown_payments` and
  any `over_62_days_old` warning.

Credit City of Ballarat, Parking Meters,
[CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
Fields are selected, filtered and reformatted.
[robots.txt](https://data.ballarat.vic.gov.au/robots.txt) disallows automated
access to this path (`/api/`). Check that your use is allowed.
See [source notes](references/source-notes.md) for coverage and errors.
