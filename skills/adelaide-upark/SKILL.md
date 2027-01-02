---
name: adelaide-upark
description: "Check how many available car parking spaces City of Adelaide UPark reports in South Australia by car park name or map area. Includes locations and unknown counts. No guaranteed vacancy, on-street bays, pricing or reservations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.place: "adelaide"
  thecolab.category: "transport"
  thecolab.source_owner: "City of Adelaide"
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
  thecolab.source_url: "https://www.upark.com.au/upark-adapter/carpark-data.json"
  thecolab.allowed_domains: "www.upark.com.au,s3.ap-southeast-2.amazonaws.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide UPark

Use Python 3.10+ with Australia/Adelaide time zone data. Start with a name or map area for a narrow lookup.

```bash
python3 scripts/cli.py --name Rundle
python3 scripts/cli.py --bbox=138.605,-34.924,138.608,-34.921 --format geojson
python3 scripts/cli.py --json
```

- `--name` matches a case-insensitive substring. `--bbox` filters locally by inclusive WGS84 point containment (west, south, east, north in degrees). Filters combine. Without filters the CLI reads the entire UPark location feed and up to ten individual reports, sequentially.
- Read `free_spaces` as a published count in spaces. Always quote `reported_at` and note **the report supplies no date or explicit zone**. The clock check assumes local Adelaide time (ACST UTC+09:30 or ACDT UTC+10:30 in daylight saving). Even a recent-looking time cannot establish the date. A count does not establish access, opening hours or a guaranteed vacancy.
- Null means unknown. `count_state` distinguishes a missing report from a clock outside the preceding 15 minutes. Only an explicit zero is zero. `partial` flags unknown counts among matches. Sites missing from the location feed, including Bowden at verification, are outside coverage.
- Use `--json` for `meta` and `results` or `--format geojson` for a FeatureCollection. The map and each report have separate URLs and UTC retrieval times. The feed has no pagination. `feed_count`, `matched` and `unknown_counts` count parks.

Credit City of Adelaide. [The state's parking dataset](https://data.sa.gov.au/data/dataset/upark-car-parks-available-spaces) licenses the space reports under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI joins locations, filters reports and withholds some counts. The [UPark terms](https://www.upark.com.au/terms-conditions/) cover parking services. No separate open licence for the website's location feed was verified.

See [source notes](references/source-notes.md) for field matching, request spacing and tests.
