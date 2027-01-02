---
name: act-outdoor-recreation
description: "Find Australian Capital Territory outdoor gym equipment, fitness circuits, neighbourhood basketball courts, skate parks, bowls and ramps by suburb, name, equipment or map box. Returns inventory records and GeoJSON, excluding bookings and live closures."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "sport-and-recreation"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.data.act.gov.au/d/282t-gecx"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT outdoor recreation

Look up ACT Government [outdoor exercise equipment](https://www.data.act.gov.au/d/282t-gecx), [recreation courts](https://www.data.act.gov.au/d/5cig-mny9) and [skate facilities](https://www.data.act.gov.au/d/t3yg-hg45) around Canberra.

```bash
python3 skills/act-outdoor-recreation/scripts/cli.py fitness --suburb Belconnen --match rings
python3 skills/act-outdoor-recreation/scripts/cli.py courts --suburb Watson --json
python3 skills/act-outdoor-recreation/scripts/cli.py skate --bbox 149.11,-35.42,149.13,-35.40 --format geojson
```

- Choose one inventory. Omit filters for all assets in it. Combine an exact suburb with a substring of the ID, asset name, equipment subtype, location, address, circuit name, surface, skate category or court type. Both filters ignore case, accents, quote style and dash style. For IDs, equipment and court types, joined spellings such as `halfpipe` also work. Fitness records describe individual pieces of equipment. Several can belong to one circuit.
- The portal selects assets intersecting the WGS84 box (west, south, east, north in degrees). GeoJSON gives complete polygons for courts and skate facilities and points for fitness equipment. Areas are in square metres.
- Cite the source URL, individual edit and portal dates and retrieval time (UTC). Report stale and partial flags and any skipped records. Use `ownership` and `maintained_by` for the listed owner and maintenance team. Missing attributes are unknown. Even an active inventory record cannot confirm public access, working order, opening hours or availability. For numbered sports fields see `act-sports-fields`. See [source notes](references/source-notes.md).

Credit © Australian Capital Territory for these filtered and reformatted data. [ACT copyright](https://www.act.gov.au/copyright) generally permits reuse of its website content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), subject to exceptions including third-party content. These datasets list no separate licence.

The ACT data portal’s robots.txt asks for one second between requests.
