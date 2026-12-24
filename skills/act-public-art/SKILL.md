---
name: act-public-art
description: "Find Canberra and ACT, Australia public art assets including sculptures, murals and mosaics by suburb, artist, location or map box. Returns inventory points and materials. Excludes a complete art catalogue, live access and permission to paint."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "community"
  thecolab.source_owner: "ACT Government"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.data.act.gov.au/d/a69k-qah8"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT public art

Look up [ACT Government artwork assets](https://www.data.act.gov.au/d/a69k-qah8)
recorded by City Services and Parks and Conservation in the Australian Capital Territory.
Private, federal and other ACT collections may be absent.

```bash
python3 scripts/cli.py --suburb Dickson --match mural
python3 scripts/cli.py --match "Lump Studio" --json
python3 scripts/cli.py --bbox 149.030,-35.287,149.031,-35.286 --format geojson
```

All filters are optional and combine. Suburb is an exact match. Use `--match` for
a substring in ID, asset name, type, location, address, description, artist or
material. Both ignore case. Supply map bounds as west,south,east,north in WGS84
decimal degrees. GeoJSON returns Points in longitude,latitude order.

Keep distinct asset IDs even when names repeat. Inventory labels may describe
locations or components of a work. A blank artist, NA or N/A means credit unknown.
Quote portal update, record edit and retrieval times in UTC and disclose stale
or partial coverage. Operational state and graffiti site labels cannot confirm
current access, condition or permission to paint.

© Australian Capital Territory. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The skill filters and reformats inventory data. It supplies no images or rights to
reproduce the works. See [source notes](references/source-notes.md).

The ACT data portal’s robots.txt asks for one second between requests.
