---
name: sa-adelaide-metro
description: "Look up South Australian Adelaide Metro bus, train and tram stops by name or stop code and list scheduled departures for a stop ID and service date. Uses official GTFS including calendar exceptions. Excludes real-time changes and journey planning."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.place: "adelaide"
  thecolab.category: "transport"
  thecolab.source_owner: "Adelaide Metro"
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
  thecolab.source_url: "https://gtfs.adelaidemetro.com.au/v1/static/latest/google_transit.zip"
  thecolab.allowed_domains: "gtfs.adelaidemetro.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide Metro scheduled departures

Run from the skill folder with Python 3.10+, the repository library and
system time zone data. Each lookup downloads the latest GTFS ZIP (about 23 MB).

```bash
python3 scripts/cli.py stops "Belair Railway Station" --json
python3 scripts/cli.py stops 16494 --bbox 138,-35,139,-34 --format geojson
python3 scripts/cli.py departures 6669 --json
```

1. Find a boarding point by case-insensitive name fragment (apostrophes and
   accents optional) or exact public
   stop code. Check the name, description and direction for multiple hits.
   Optional `--bbox minLon,minLat,maxLon,maxLat` tests WGS84 point containment
   locally, including boundaries. GeoJSON returns longitude then latitude.
2. Pass the exact **stop_id** from the result to `departures`. This differs
   from the public code. Add `--date YYYY-MM-DD` for another service date.
   The default is today in Australia/Adelaide (ACST or ACDT).
3. Report the service date, feed validity, retrieval time and source. Times
   are scheduled GTFS hours, minutes and seconds for the whole service day,
   including past times. Hours of 24 or more continue past midnight. Check
   the previous service date too for early morning calls. Preserve raw times
   around daylight saving changes. Include any partial-result warning
   giving the count and IDs of stops with unusable names or coordinates.

No live cancellations, delay estimates, itinerary or ticketing information.
Do not infer that a trip runs from its scheduled time. Keep approximate and
conditional pickups explicit. Pickup type 0 means regular, 2 requires a call
and 3 requires coordination with the driver. Return any booking rule ID as
published. The CLI omits final stops and no-pickup calls. It does not
resolve booking rules. Stop searches can include arrival-only platforms.

Data and trimmed fixture from Adelaide Metro via [Data SA](https://data.sa.gov.au/data/dataset/https-gtfs-adelaidemetro-com-au)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
See [source notes](references/source-notes.md) for parsing and verification.

The GTFS host returned HTTP 403 for robots.txt, so crawler rules are unknown.
