---
name: melbourne-parking-sensors
description: "Check Melbourne, Australia on-street parking sensor readings by zone number, kerbside ID or bounding box. Use for reported vehicle presence and timestamps, including stale sensors. Does not cover fees, restrictions, off-street car parks or guarantee a free bay."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "transport"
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
  thecolab.source_url: "https://data.melbourne.vic.gov.au/api/explore/v2.1/catalog/datasets/on-street-parking-bay-sensors"
  thecolab.allowed_domains: "data.melbourne.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne on-street parking sensors

Choose one parking zone, kerbside ID or WGS84 map box. Run from this skill directory.

```bash
python3 scripts/cli.py --zone 7981 --limit 2
python3 scripts/cli.py --bay 9344 --json
python3 scripts/cli.py --bbox 144.95,-37.806,144.951,-37.805 --limit 3 --format geojson
```

- Report the sensor reading with both timestamps and the warning. The City says
  sensors do not operate on public holidays. Construction can block bays that
  read Unoccupied. Neither reading establishes availability or permission to park.
- Present means vehicle detected. A sensor with a feed update over 15 minutes
  old returns unknown with the original report separately. Status timestamps
  can be much older than feed updates. Times are UTC with explicit offsets
  (Melbourne local time uses Australia/Melbourne including daylight saving).
- One page in ascending kerbside ID order. Use `--limit` (1–100, default 50)
  and pass `meta.next_offset` to `--offset` until null. Counts can change.
  Never describe a page marked partial as the whole area.
- The API filters sensor points inside `--bbox minLon,minLat,maxLon,maxLat`
  in decimal degrees. GeoJSON implies machine output. No match is an error.

[City of Melbourne, On-street Parking Bay Sensors](https://data.melbourne.vic.gov.au/explore/dataset/on-street-parking-bay-sensors/)
is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the City
and indicate filtering and added freshness labels. robots.txt disallows automated access to this path; check that your use is allowed.

See `references/source-notes.md` for field and error details. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live check.
