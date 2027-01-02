---
name: wa-boat-ramps
description: "Find public boat ramps and paddle craft launch points in Western Australia by name, primary type or map box. Look up listed trailer parking, ramp and finger jetty counts. No live access, safety or vacancy information."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "wa"
  thecolab.category: "transport"
  thecolab.source_owner: "Department of Transport, Western Australia"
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
  thecolab.source_url: "https://catalogue.data.wa.gov.au/dataset/boat-ramps"
  thecolab.allowed_domains: "catalogue.data.wa.gov.au,public-services.slip.wa.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# WA public boat ramps

Find entries in the Department of Transport's launch directory. This is an
inventory with no live access, safety, closure or parking availability data.

```bash
python3 skills/wa-boat-ramps/scripts/cli.py find "Jurien Bay"
python3 skills/wa-boat-ramps/scripts/cli.py find "Halls Head Parade" --kind unsealed --json
python3 skills/wa-boat-ramps/scripts/cli.py find --kind paddle --bbox 115,-33,116,-31 --format geojson
```

- Optional text matches part of a name or asset description, ignoring case.
  Many sites lack a name. Use a map box for area searches. A missing match
  says nothing about launches outside this directory.
- `--kind` matches the **primary** type only (`sealed`, `unsealed` or
  `paddle`). Keep any secondary type with the record. Multiple records
  can share a name.
- `--bbox` takes west,south,east,north in WGS84 degrees. It selects points
  inside or on the boundary locally. GeoJSON uses longitude then latitude.
- Report ramp, trailer parking space, car parking space and finger jetty
  counts separately. Null means unreported. The publisher's parking category
  can conflict with the counts. Preserve both and flag discrepancies.
- Follow `meta.next_page` with `--page N` until null (25 records per page).
  `latest_data` is the catalogue's last data update. Individual inspections
  are undated. Retrieval time is UTC.
- No matches, bad inputs or a page past the end exit 2. Blocked requests
  exit 4, network failures 5 and changed or incomplete responses 6.

## Attribution and checks

Department of Transport (2022), [Public Boat Ramps (DOT-033)](https://catalogue.data.wa.gov.au/dataset/boat-ramps),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI selects
fields, filters records and requests WGS84 coordinates. The fixture is a
trimmed extract. See [source notes](references/source-notes.md).

`scripts/test_contract.py` runs offline. `scripts/smoke_test.py` adds a live read.
