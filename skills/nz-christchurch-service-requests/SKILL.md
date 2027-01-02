---
name: nz-christchurch-service-requests
description: "Check whether a problem has already been reported near a Christchurch, New Zealand address: water leaks, dumped rubbish, graffiti, potholes, overgrown vegetation, fallen trees, broken street lights and other Snap Send Solve reports sent to Christchurch City Council, with report times and counts by type. Says what was reported and when, not whether it was fixed. Christchurch only. Does not lodge a report."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "community-and-support"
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
  thecolab.source_url: "https://gis.ccc.govt.nz/server/rest/services/OpenData/Communication/FeatureServer/0"
  thecolab.allowed_domains: "gis.ccc.govt.nz,www.arcgis.com"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch service requests

Reports that people sent to Christchurch City Council with the Snap Send Solve
app, from the council's open data. Run from the repository root.

```bash
python3 skills/nz-christchurch-service-requests/scripts/cli.py reports --type "water leak" --address "53 Hereford Street" --radius 800 --json
python3 skills/nz-christchurch-service-requests/scripts/cli.py reports --type "overgrown" --lat -43.53 --lon 172.64 --days 90 --json
python3 skills/nz-christchurch-service-requests/scripts/cli.py reports --type "dumped rubbish" --since 2026-12-01 --until 2026-12-07 --limit 50 --page 2 --json
python3 skills/nz-christchurch-service-requests/scripts/cli.py counts --address "53 Hereford Street" --days 365 --json
```

- `reports` lists reports newest first. `counts` counts them by type. Both
  cover the last 30 calendar days including today unless you give `--days`, or `--since` and `--until`
  (New Zealand dates, both included).
- Place: `--address` (a Christchurch street address, looked up in the council's
  own address list), `--lat` with `--lon`, or `--bbox west,south,east,north`.
  `--radius` is 100 to 5000 metres, default 300. With no place, the whole city.
- `--type` takes a published type or part of one. `meta.incident_types_matched`
  shows what it matched: "rubbish" covers several types. An unknown type is an
  error that lists them all. The council renamed types over the years, so
  "graffiti" matches old and new names. Codes such as `HAZ_TR_VEHICLE` are
  shown as published.

## Reading the answer

- **A report is not a repair status.** The source never says whether a problem
  was looked at or fixed. Say when it was reported and stop there.
- **No match means no app report**, in that area and period. Reports by phone,
  email or web form are not here.
- Exact places are left out on purpose, with the notes, addresses and photos
  that the source also holds, because they can identify people. Say "within
  300 metres", not "at number 12".
- `meta.latest_data` is the newest report in the whole feed. The council loads
  the feed about hourly. A `STALE` warning means that it has stopped.
- `meta.partial` is true when records were unreadable or missing. `has_more`
  means that another `--page` exists. Times are New Zealand time.
- To report something, use the council's website or app. For an urgent water
  leak or a danger, phone the council. This tool sends nothing.

Data: [Christchurch City Council, Snap Send Solve (OpenData)](https://www.arcgis.com/home/item.html?id=e25b0d8962f74c39be142f9546eaff77),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the council.
See [references/source-notes.md](references/source-notes.md) for fields and limits.
