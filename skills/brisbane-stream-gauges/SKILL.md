---
name: brisbane-stream-gauges
description: "Look up recent Brisbane City Council stream heights in metres AHD and rainfall readings in millimetres in Queensland, Australia by sensor, place or map box. Raw five-minute telemetry only. Excludes water depth, flood warnings, forecasts and safety advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "environment-and-weather"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/telemetry-sensors-rainfall-and-stream-heights"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane rainfall and stream gauges

Read recent [council telemetry](https://data.brisbane.qld.gov.au/explore/dataset/telemetry-sensors-rainfall-and-stream-heights/).
Run from this directory

```bash
python3 scripts/cli.py --place Moggill
python3 scripts/cli.py --sensor E1588 --json
python3 scripts/cli.py --bbox 152.8,-27.6,152.9,-27.5 --format geojson
```

- Omit filters for all council sensors. Combine `--place` (substring of the
  location label), `--sensor` (exact ID) and `--bbox west,south,east,north`.
  Text ignores case. The map box uses inclusive point containment, filtered
  locally. GeoJSON returns WGS84 longitude, latitude in decimal degrees.
- Return the most recent numeric reading per sensor among the newest
  twelve five-minute intervals. Include its own `measured` time in AEST
  (UTC+10 all year). It can precede `meta.latest_data`, the newest interval.
  Dashes and missing columns are unknown. Preserve explicit zeroes.
- Stream Height AHD is elevation in metres relative to Australian Height
  Datum. Rainfall is the raw interval value in millimetres. Avoid treating
  these as water depth or rainfall totals. The council publishes unprocessed
  telemetry. This cannot establish flood status or safety.
- Include both source links, attribution, retrieval time and partial
  coverage notice. The entire directory is read. `intervals_read` and
  `intervals_total` describe the deliberately limited time window, so
  `paging_complete` is normally false. An unmatched filter gives an error.

## Access and attribution

Credit Brisbane City Council under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The CLI joins [sensor metadata](https://data.brisbane.qld.gov.au/explore/dataset/telemetry-sensors-rainfall-and-stream-heights-metadata/)
to readings and selects the latest available value in the window.
[Council terms](https://data.brisbane.qld.gov.au/terms/terms-and-conditions/)
apply. robots.txt disallows automated access to this path. Check that your
use is allowed.

See `references/source-notes.md` for timestamp checks. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for live checks.
