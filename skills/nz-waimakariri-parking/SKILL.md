---
name: nz-waimakariri-parking
description: "Find where to park in Rangiora, Kaiapoi, Woodend, Pegasus, Oxford and other Waimakariri towns (north Canterbury): mobility (disabled) parks, loading zones, EV-only and motorcycle parks, P5 to P180 time limits by street, school-time no stopping areas, and council car parks with their number of spaces. From the council's parking map, with coordinates. No live free spaces, prices, fines, permits, Christchurch or Selwyn."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "waimakariri"
  thecolab.category: "transport"
  thecolab.source_owner: "Waimakariri District Council"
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
  thecolab.source_url: "https://gisservices.waimakariri.govt.nz/arcgis/rest/services/Parking/Waimakariri_District_Council_Parking/MapServer"
  thecolab.allowed_domains: "gisservices.waimakariri.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Waimakariri parking map

```bash
python3 scripts/cli.py find mobility --town Rangiora --json
python3 scripts/cli.py find loading --town Rangiora
python3 scripts/cli.py find time-limit --town Kaiapoi --street "Hilton Street"
python3 scripts/cli.py find car-park --json
python3 scripts/cli.py find ev --bbox 172.59,-43.31,172.60,-43.30 --format geojson
python3 scripts/cli.py places
```

`find` takes one kind: `mobility`, `loading`, `ev`, `motorcycle`, `authorised`, `no-stopping`,
`time-limit`, `car-park` or `all`. `places` lists the towns and streets on the map.

- The council calls this map illustrative and indicative only, and dates its parking schedule March
  2023 (`latest_data`). Say so in the answer. **The signs on the street decide.**
- `null` means the map does not say. It never means free, unlimited or unrestricted. No fee is
  filled in anywhere, so do not say that parking is free.
- `time_limit` is as printed: `P120` is 120 minutes. `hours` is given for a few streets only.
- `mapped_as` is `point`, `street section` or `car park`. A point has no count of spaces.
  `spaces` is given for some street sections and car parks.
- `monitored_by_council` is the council's yes or no for parking checks.
- Some places have no town or street on the map. A `--town` search leaves them out and says so.
- `--street` takes words from a name and treats St and Street, Rd and Road as the same.
- `--bbox minLon,minLat,maxLon,maxLat` is WGS84 and applied here. It keeps every place whose own
  box touches it. `--format geojson` adds the full shapes.
- An empty `results` means the map has none of that kind there. `partial: true` identifies empty layers or
  places whose position could not be read.

It has no live free spaces, prices, fines or permits, and no Christchurch City or Selwyn parking. For
Wellington use `wellington-mobility-parking`. See [source notes](references/source-notes.md).

## Reuse

CC BY 4.0, from the council's
[OpenMaps disclaimer](https://www.arcgis.com/home/item.html?id=a2b9725b83064b7d852fc8e6ebdab615).
Credit Waimakariri District Council.
