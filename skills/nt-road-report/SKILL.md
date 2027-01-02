---
name: nt-road-report
description: "Read Northern Territory, Australia road closures, flooding, vehicle and weight restrictions and roadworks from Road Report NT. Filter listed obstructions by road name or map area and return dated location and access wording. Excludes route planning, forecasts and clearance to travel."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "transport"
  thecolab.source_owner: "Northern Territory Government"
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
  thecolab.source_url: "https://roadreport.nt.gov.au/"
  thecolab.allowed_domains: "roadreport.nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Road Report NT

Run from the skill folder with Python 3.10+ and public internet access.

```bash
python3 scripts/cli.py --road "Stuart Highway" --json
python3 scripts/cli.py --limit 3
python3 scripts/cli.py --bbox 129,-26,138,-11 --limit 2 --format geojson
```

- Read one Northern Territory Government obstruction list. This covers
  reported restrictions, including works, on government-controlled roads.
  It cannot establish that a road is open, safe or suitable for a vehicle.
  No separate future works schedule, route search or named region field
  is supplied by this endpoint.
- Optionally combine `--road` (substring) and `--restriction` (exact label
  such as `Road Closed` or `With Caution`). Both ignore case. State which
  filters were used. A road may have several affected sections or restriction
  types. Keep location, obstruction, restriction and source comments together.
- `--bbox minLon,minLat,maxLon,maxLat` uses inclusive local containment of
  **either endpoint** in WGS84 degrees. A segment crossing the box can be
  missed. GeoJSON shows a Point or MultiPoint in longitude, latitude order.
  No line is drawn between the endpoints.
- Most recently updated records come first. `--limit` defaults to 20
  (1–500). Report `total_matches` and `truncated`. `--json` returns
  `meta` and `results`. `--format geojson` returns a FeatureCollection.
- Quote each record's own update time. The CLI assumes NT local time
  (ACST, UTC+09:30 all year). Retrieval is UTC. Report old records as such.
  The [Road Report NT disclaimer](https://roadreport.nt.gov.au/) warns
  that conditions can change quickly or remain unchanged for weeks.
  The feed has no refresh timestamp. Its freshness is unknown.

The [NT Government copyright statement](https://nt.gov.au/page/copyright-disclaimer-and-privacy)
restricts reuse to permitted fair dealing for private study, research,
criticism or review, or express Creative Commons terms. No open licence
or general commercial permission is assumed. See `references/source-notes.md`
for date, error and verification details.
