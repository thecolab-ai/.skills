---
name: au-nz-fireballs
description: "Look up historical bright meteor (fireball or bolide) detections around Australia and New Zealand in the NASA/JPL catalogue by UTC year or geographic box. Returns reported peak times, coordinates, energies and available heights and speeds. No real-time sightings, forecasts or impact warnings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz,au"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "NASA/JPL Center for Near Earth Object Studies"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://ssd-api.jpl.nasa.gov/fireball.api"
  thecolab.allowed_domains: "ssd-api.jpl.nasa.gov"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Historical fireballs near Australia and New Zealand

Use the [NASA/JPL fireball catalogue](https://cneos.jpl.nasa.gov/fireballs/)
for bright meteor reports from US Government sensors. These are historical
records with incomplete coverage, delays and possible revisions. A missing
report cannot rule out a sighting. Positions are at peak brightness and
do not identify a landing site.

```bash
python3 skills/au-nz-fireballs/scripts/cli.py --year 2025
python3 skills/au-nz-fireballs/scripts/cli.py --bbox 110,-45,154,-10 --json
python3 skills/au-nz-fireballs/scripts/cli.py --bbox=-180,-48,-175,-40 --format geojson
python3 skills/au-nz-fireballs/scripts/cli.py --json
```

- Default coverage is 110°E east to 175°W between 57°S and 10°S.
  Includes neighbouring countries and sea. Use an optional WGS84
  west,south,east,north box within it, inclusive. Split boxes at ±180°.
  Combine with `--year` for the UTC year of peak brightness from 1988 onward.
- Filtering is local over one complete catalogue response. JSON has
  `results` and GeoJSON has Point features. Quote peak UTC, longitude
  and latitude in degrees, approximate radiated energy in 10¹⁰ joules,
  estimated impact energy in kilotons, height in km and speed in km/s.
  Null means unavailable.
- `meta.latest_data` is the newest global peak, including unlocated
  reports. Publication time is unknown. Show the retrieval time too.
  `total` counts matching located reports. `catalogue_count` and
  `unlocated_count` are global. When `partial` is true, report the skipped
  rows and reasons. There are no additional pages.
- [JPL fair use](https://ssd-api.jpl.nasa.gov/doc/) requires an identifying
  User-Agent with contact details, one request at a time, necessary requests
  only, caching where practical and backing off on errors. Run sequentially,
  respect Retry-After and avoid repeated calls on failures. Do not embed the
  API in a website. Results are cached locally for 24 hours. CNEOS describes
  these reports as provided for public release and does not independently
  verify them. No separate data licence is assumed. See
  [source notes](references/source-notes.md).

A search with no located matches exits 6 if a skipped record could be in the requested year.
