---
name: nz-christchurch-on-street-parking
description: "Look up what street parking costs and how long you can stay near a Christchurch, New Zealand address: metered hourly rate, P60 or P120 time limit, the hours it applies, number of spaces, clearways and the PayMyPark area code. Council records of kerbside car parking only. Not car park buildings, mobility, loading or motorcycle parks, live vacancies, fines or permission to park."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "transport"
  thecolab.source_owner: "Christchurch City Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://gis.ccc.govt.nz/server/rest/services/OpenData/Road/MapServer/10"
  thecolab.allowed_domains: "gis.ccc.govt.nz,www.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch on-street parking

Kerbside car parking recorded by Christchurch City Council: price, time limit,
hours and PayMyPark area. Run from the repository root.

```bash
python3 skills/nz-christchurch-on-street-parking/scripts/cli.py --address "53 Hereford Street" --summary --json
python3 skills/nz-christchurch-on-street-parking/scripts/cli.py --area I4 --json
python3 skills/nz-christchurch-on-street-parking/scripts/cli.py --lat -43.5334 --lon 172.6386 --radius 150 --control metered --json
python3 skills/nz-christchurch-on-street-parking/scripts/cli.py --bbox 172.636,-43.534,172.640,-43.532 --format geojson
```

- Start with a place and `--summary`. It groups the kerbs that share the same
  price, limit, hours, area and service status, nearest first. Without it, each
  kerb is a row.
- Place: `--address` (looked up in the council's own address list), `--lat` with
  `--lon`, or `--bbox west,south,east,north`. `--radius` is up to 2000 metres,
  default 200. The source has no street names, so describe results by distance.
- `--area` is one exact PayMyPark code. A code with no kerb in this data is an
  error that lists the known codes. `--control` is `metered`, `time-restricted`
  or `unrestricted`.

## Reading the answer

- `hourly_rate_nzd` is dollars an hour as published. **Null means no rate is
  recorded, not free.** `rate_note` marks metered kerbs with no rate. A published
  0 stays 0.
- `P60` is a 60 minute limit. Give the hours with every price and limit, in the
  source's words. Null hours are not recorded, so do not assume "all day".
- Say so when `service_status` is `Temporarily unavailable` or `clearway` is `Yes`.
- Give `last_edited` (or `oldest_edit` in a summary). Some records are over a year
  old. The signs and the meter decide. Do not work out a total cost or say that
  someone may park.
- No records near a place does not mean that parking is free or allowed there.
- `meta.partial` true means that some records did not arrive or were unreadable.
  Times are New Zealand time.

For car park buildings and off-street sites use `christchurch-off-street-parking`.

Data: [Christchurch City Council, On-Street Parking Casual (OpenData)](https://www.arcgis.com/home/item.html?id=cc277a6e57874d58962092d2c878bd27),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the council.
See [references/source-notes.md](references/source-notes.md) for fields and limits.
