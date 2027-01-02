---
name: flamingo-gbfs
description: "Find Flamingo e-scooters in the latest published snapshot for Auckland, Christchurch, Wellington, Porirua, Tauranga, Dunedin, Palmerston North and Waimakariri: how many there are, where they are and their range in metres. Use for scooters near a place or a city's scooter count in that snapshot. Flamingo only, not Lime or other operators. Do not use for trip histories, trajectories, Ride Report aggregates, or GTFS timetables."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland,canterbury,wellington,bay-of-plenty,otago,manawatu-whanganui"
  thecolab.category: "transport"
  thecolab.source_owner: "Flamingo"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "60s"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://data.rideflamingo.com/gbfs/3/auckland/gbfs.json"
  thecolab.allowed_domains: "data.rideflamingo.com"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Flamingo e-scooters (GBFS)

Read the public GBFS 3.x files for eight NZ cities on `data.rideflamingo.com`. Use
`scripts/cli.py`. Every data command accepts `--json`. Human text is the default.

`vehicles` returns one `vehicle_status` snapshot only. It does not
return trips, routes, or rental deep links. Wait for the feed `ttl` before
requesting that same file again. Read `references/source-notes.md` for the
verified licence, timestamps, and bounds.

## Commands

```bash
python3 scripts/cli.py discovery --json
python3 scripts/cli.py system --json
python3 scripts/cli.py vehicles --limit 20 --json
python3 scripts/cli.py vehicles --city christchurch --limit 20 --json
python3 scripts/cli.py vehicles --bbox 174.6,-37.0,174.9,-36.7 --limit 5 --format geojson
```

Every command takes `--city`: `auckland` (the default), `christchurch`,
`dunedin`, `palmerston-north`, `porirua`, `tauranga`, `waimakariri` or
`wellington`. Any other city is an error. Say which city an answer is for
(`meta.city`).

`discovery` lists feeds whose URLs stay on that city's GBFS path. `system`
reads `license_id` from `system_information`. `vehicles` reads that
snapshot. `--bbox` keeps points inside the box after that single download.
`--limit` is 1 to 100. `--format geojson` emits a WGS84 FeatureCollection.

The city's total is the `source vehicle_count` line in `warnings`; it includes
reserved and disabled scooters (`is_reserved`, `is_disabled`). A `stale:` warning
means the source has not updated for over an hour: do not call those positions current. The same goes for a warning that
the age of the positions is unknown.

## Boundaries

- One command performs one GET, or reuses a response still inside its feed ttl.
- Vehicle range stays in metres. Timestamps keep the source offset.
- The discovery file's `last_updated` is not the vehicle snapshot time.
- Ride Report, GTFS, station files, alerts, and geofences are out of scope.

## Resources

- `scripts/cli.py` — canonical command entrypoint
- `scripts/test_contract.py` — deterministic contract and parser fixtures
- `scripts/smoke_test.py` — fixture checks and a bounded live probe
- `references/source-notes.md` — licence, ttl, and field rules
