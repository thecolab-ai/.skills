---
name: adelaide-vehicle-positions
description: "Find recently reported Adelaide Metro vehicle locations in South Australia by route, GTFS trip ID or map area, with measurement times and occupancy labels where supplied. No arrival predictions or guaranteed seating."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.place: "adelaide"
  thecolab.category: "transport"
  thecolab.source_owner: "Adelaide Metro – Department for Infrastructure and Transport, South Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://gtfs.adelaidemetro.com.au/v1/realtime/vehicle_positions/debug"
  thecolab.allowed_domains: "gtfs.adelaidemetro.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide Metro vehicle reports

From this folder with the repository library and Australia/Adelaide zone data, run one lookup.

```bash
python3 scripts/cli.py --route GLNELG --json
python3 scripts/cli.py --bbox 138.5,-35,138.7,-34.8 --format geojson
```

- Supply a route ID (case insensitive), exact `--trip-id` or WGS84
  `--bbox` (west,south,east,north in degrees, inclusive). Filters combine.
  Use a fresh trip ID from a vehicle or arrival report. Omit the output
  flag for text. `--format json` also returns structured data.
- Give the measured time and age in seconds with every location, plus
  the feed time, retrieval time and source link. Times use Adelaide local
  offsets (ACST or ACDT) except retrieval in UTC. The GTFS service date
  may be the previous day. Direction IDs are route-specific.
- Quote occupancy labels as reported. Null means unknown. A vehicle
  report cannot establish that a service will run or seats are available.
  See `adelaide-live-arrivals` for predictions.
- Coverage is partial even with a complete download. Counts describe
  feed entities and matches. Reject snapshots over 90 seconds old.
  Exclude older measurements and then positions outside 137–140°E,
  34–36°S, counting each exclusion. Report any skipped records using
  `skipped_count` and `skipped_ids` (entity IDs or one-based positions
  such as `#2` when the ID is unreadable).
- No match returns an empty list or FeatureCollection with a warning.
  Distinguish zero matches from a feed listing no vehicles (`total` zero).
  Neither establishes location, service or filter validity. Never reuse
  a snapshot or poll continuously.

Credit Adelaide Metro – Department for Infrastructure and Transport, South Australia.
[Data SA](https://data.sa.gov.au/data/dataset/adelaide-metro-real-time-passenger-information)
lists [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The
[developer information](https://www.adelaidemetro.com.au/developer-info)
excludes the piping shrike emblem, images and trademarked material.
The CLI and trimmed fixture filter and reformat feed data. The feed
host returned HTTP 403 for robots.txt so directives could not be verified.
See [source notes](references/source-notes.md).
