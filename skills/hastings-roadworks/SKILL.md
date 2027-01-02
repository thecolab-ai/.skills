---
name: hastings-roadworks
description: "Look up roadworks by road or map area on Hastings District Council’s public map in Hawke’s Bay, New Zealand. Returns point and line dates, work descriptions and sections where published. Excludes closures, bridge restrictions and live traffic."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "hawkes-bay"
  thecolab.place: "hastings"
  thecolab.category: "transport"
  thecolab.source_owner: "Hastings District Council"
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
  thecolab.source_url: "https://services1.arcgis.com/8L3DQUzjrkgEmDpQ/arcgis/rest/services/Roadworks_Public/FeatureServer"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hastings roadworks

Run from the skill folder with Python 3.10+ and internet access.

```bash
python3 scripts/cli.py --road "Omahu Road"
python3 scripts/cli.py --road "Ellis Wallace" --format json
python3 scripts/cli.py --bbox 176.80,-39.62,176.82,-39.60 --format geojson
```

Search [Hastings District Council’s map](https://www.hastingsdc.govt.nz/services/roads-and-streets/road-works/)
by a case-insensitive substring of the published road name, a WGS84 box
(west,south,east,north in degrees), or both. The box selects intersections.
Use `--json` or `--format json` for records and `--format geojson` for features.
An unknown name exits 2. A box alone with no results means coverage is unknown.

Report the road, layer and object ID, section and description if available,
and the listed start and end in Pacific/Auckland with offsets. Include the
source, layer edit times and retrieval time in UTC. Totals count features
before road filtering within the requested extent. Layer 0 points describe
works. Layer 1 lines omit section and description. They can overlap or
disagree. Keep both. Never count them as separate projects by default.

Only the Roadworks category is included. This can cover cycleways and
past or future dates. No defects liability records, bridge restrictions or
separate road closure layers. No inference of activity, access or completion.
Missing or partial feeds and layer edits older than 120 days fail the lookup.

© [Hastings District Council](https://www.hastingsdc.govt.nz/our-council/about-this-site/copyright-and-privacy/).
Council data may be copyright and third-party material belongs to its
providers. No open licence identified for these layers. Do not assume
redistribution or commercial rights. See [source notes](references/source-notes.md).
