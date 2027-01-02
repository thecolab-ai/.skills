---
name: melbourne-park-facilities
description: "Find public barbecues (BBQs) and drinking fountains in the City of Melbourne, Victoria, Australia by park, street or map box. Get the asset location, equipment description and evaluation date. Excludes real-time condition, water quality, availability and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "City of Melbourne"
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
  thecolab.source_url: "https://data.melbourne.vic.gov.au/api/explore/v2.1/catalog/datasets"
  thecolab.allowed_domains: "data.melbourne.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne drinking fountains and public barbecues

Run from the skill folder. Select one inventory with `--kind bbq` or
`--kind fountain`. These cover the City of Melbourne municipality.

```bash
python3 scripts/cli.py --kind bbq --search "Royal Park" --limit 2
python3 scripts/cli.py --kind fountain --search "Bourke Street" --limit 2 --json
python3 scripts/cli.py --kind fountain --bbox 144.963,-37.815,144.966,-37.812 --limit 2 --format geojson
```

- Search for text anywhere in the property name or location description,
  ignoring case. Matches may include cross streets and nearby landmarks.
  `--bbox minLon,minLat,maxLon,maxLat` filters by WGS84 point in decimal
  degrees and can be combined with text. GeoJSON returns Points.
- Report asset IDs and descriptions. One barbecue asset may have multiple
  hotplates. Counts refer to listed assets. Current condition, water quality,
  opening hours and availability are unknown.
- Show the processing timestamp with any evaluation date. A missing date
  means unknown. Evaluation dates are local to Australia/Melbourne (AEST or
  AEDT depending on daylight saving).
- One page in numeric ID order. Report the total. Use `--limit` (1–100,
  default 20) and set `--offset` to `meta.next_offset` until null.

City of Melbourne [Drinking fountains](https://data.melbourne.vic.gov.au/explore/dataset/drinking-fountains/)
and [Public barbecues](https://data.melbourne.vic.gov.au/explore/dataset/public-barbecues/),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the City
and identify the selected, filtered and reformatted data.
robots.txt disallows automated access to this path; check that your use is allowed.

See `references/source-notes.md` for completeness and freshness. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.
