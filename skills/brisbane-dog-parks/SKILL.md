---
name: brisbane-dog-parks
description: "Find dog off-leash areas in Brisbane, Queensland, Australia by park, suburb, map box, fencing, lighting, small dog enclosures or agility equipment. Read off-leash boundaries and facilities. Excludes real-time closures, hours and legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/park-dog-off-leash-areas"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane dog parks

Run from the skill folder. Each result describes an off-leash area within
a park. Retain the fence type and the date of the council inventory.
Current access, hours and temporary closures are unknown.

```bash
python3 scripts/cli.py --suburb 'New Farm'
python3 scripts/cli.py --small-dogs --fencing full --limit 3 --json
python3 scripts/cli.py --bbox 153,-27.5,153.06,-27.4 --limit 2 --format geojson
```

- Combine whole `--suburb`, part of a name with `--park`, `--fencing`
  (full, partial or none), `--lighting`, `--small-dogs` (separate enclosure)
  and `--agility` (equipment). All selected conditions must match.
- `--bbox minLon,minLat,maxLon,maxLat` selects council reference points in
  WGS84 decimal degrees. A boundary can extend beyond the box. GeoJSON
  includes the full off-leash Polygon or MultiPolygon.
- Show the total count. Results are ordered by park name and object ID.
  Use `--limit` (1–100, default 20) and `--offset` with `meta.next_offset`
  until null. A park may contain multiple areas.
- See `references/source-notes.md` for update and error handling. Run
  `scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.

[Dog off-leash areas](https://data.brisbane.qld.gov.au/explore/dataset/park-dog-off-leash-areas/),
© Brisbane City Council 2026, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the council and include the update date. This skill filters and
reformats the council data.
robots.txt disallows automated access to this path; check that your use is allowed.
