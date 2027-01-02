---
name: melbourne-pedestrian-counts
description: "Look up City of Melbourne pedestrian counts in Victoria, Australia. Find pedestrian sensors by street, get hourly foot traffic on a date or minute readings from the last hour. Counts crossings, not unique visitors or crowd size."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne zone data and network access"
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
  thecolab.source_url: "https://data.melbourne.vic.gov.au/explore/dataset/pedestrian-counting-system-past-hour-counts-per-minute/"
  thecolab.allowed_domains: "data.melbourne.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne Pedestrian Counts

From this directory, find the sensor first. Pass its numeric `location_id` to a counts command.

```bash
python3 scripts/cli.py sensors "Bourke Street Mall" --json
python3 scripts/cli.py sensors --bbox 144.96,-37.82,144.97,-37.81 --format geojson
python3 scripts/cli.py hourly 3 2026-12-20 --json
python3 scripts/cli.py recent 3 --json
```

- `sensors` reads the whole directory. Optionally match part of the description or code,
  ignoring case. Check `note` for relocations. Status A means expected to be active.
  The directory has no per-record update time. Installation dates may be missing.
  A WGS84 box (west,south,east,north) includes boundary points and filters locally.
  GeoJSON uses longitude then latitude.
- `hourly` returns the published `pedestriancount` for each available Melbourne hour
  on YYYY-MM-DD. The city describes this archive as monthly. Dates may be missing.
  The local `hourday` label has no offset. Clock change days are always flagged partial.
- `recent` returns `total_of_directions` for each available minute in the last
  60 completed minutes. Compare `latest_data` with `window_end_exclusive`.
  Updates are nominally every 15 minutes and can lag. Times are Australia/Melbourne
  (AEST or AEDT), with UTC retrieval times.
- These are crossings at a sensor. People can cross repeatedly. Never fill gaps
  with zeros. `paging_complete` covers the API pages. `partial` flags gaps in
  the selected period. No records means activity unknown. Duplicate timestamps fail.

## Access and attribution

[City of Melbourne Open Data](https://data.melbourne.vic.gov.au/explore/dataset/pedestrian-counting-system-past-hour-counts-per-minute/)
licenses these datasets under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the City of Melbourne and indicate changes. The sample trims records and
the CLI filters them and adds local timestamps. [robots.txt](https://data.melbourne.vic.gov.au/robots.txt)
disallows automated access to this path (`/api/`). Check that your use is allowed.

See [source notes](references/source-notes.md) for all three datasets and test scripts.
