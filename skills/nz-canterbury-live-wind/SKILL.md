---
name: nz-canterbury-live-wind
description: "Check how windy it is right now at Environment Canterbury's (ECan) monitoring stations in Christchurch (Woolston), Kaiapoi, Rangiora and Geraldine: measured wind speed in km/h, direction and reading time, updated about every 10 minutes. Finds the nearest reporting station to a place and says when a station such as Ashburton or Timaru (Washdyke) has stopped. No forecasts, gusts, wind warnings, history, airport or mountain wind, or spraying, flying or safety advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Environment Canterbury"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://gis.ecan.govt.nz/arcgis/rest/services/Public/Wind_Gauge_Data/MapServer/0"
  thecolab.allowed_domains: "gis.ecan.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canterbury live wind

The latest measured wind at Environment Canterbury's monitoring stations, which update about every 10 minutes.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --station Rangiora --json
python3 scripts/cli.py --lat -43.9 --lon 171.75
python3 scripts/cli.py --station Ashburton
```

- With no options it lists every station that has reported in the last 60 minutes. On 30 December 2026 that was Geraldine, Kaiapoi, Rangiora and Woolston (Christchurch).
- `--lat` and `--lon` (WGS84) list reporting stations nearest first, within 50 km unless `--radius-km` says otherwise. A note says when a closer station is not reporting.
- Washdyke is the Timaru station. An unknown name is an error that lists all the stations.
- Readings dated in the future are rejected. If no station is current and no station name was requested, the command fails and gives the newest reading's time.

## Read the answer correctly

- Give the station, `wind_speed_kmh`, direction and `measured_at` (New Zealand time) together. The wind at a station can be quite different from the wind a few kilometres away, so give the distance too.
- `current` false means an old reading. Ashburton, St Albans and Washdyke had stopped by December 2026. Never offer those figures as the wind now.
- Direction is the source's compass point and degrees. Null means it was not recorded. The source does not say so, but wind direction normally names where the wind comes from.
- The layer has a field called `windmax` with no stated meaning or unit. It is left out, so there are no gusts here.
- These are measurements, not a forecast or a warning. Do not judge whether it is safe to spray, burn, fly, sail or work at height. For forecasts and warnings use a MetService skill.
- If `meta.partial` is true, say what is missing from `meta.notes` and `meta.skipped`.

Data: Environment Canterbury through [Canterbury Maps](https://canterburymaps.govt.nz/help/open-data/), CC BY 4.0 unless stated otherwise. The layer states nothing else. Credit both.

[Source notes](references/source-notes.md) covers the fields and checks. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live reading.
