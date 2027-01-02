---
name: nz-land-access-cases
description: "Find the Outdoor Access Commission's (Herenga ā Nuku) New Zealand casework near a place: overseas investment (OIO) consents with public access conditions, enquiries about stopping unformed legal 'paper' roads, and high country tenure reviews, with status and dates. Use for 'has the paper road here been looked at for stopping' or 'OIO access conditions near Wānaka'. A dated snapshot, not consent decisions, council road notices, tracks open to walk or legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Herenga ā Nuku Aotearoa, the Outdoor Access Commission"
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
  thecolab.source_url: "https://maps.herengaanuku.govt.nz/maps/rest/services/Herenga_a_Nuku_Cases/MapServer"
  thecolab.allowed_domains: "maps.herengaanuku.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand land access cases

Run from this skill directory. Add `--json` for machine-readable output.

```bash
python3 scripts/cli.py cases --near -44.7,169.1 --radius-km 30
python3 scripts/cli.py cases --kind oio --case-status active --limit 10 --json
python3 scripts/cli.py cases --oio-consent 201510011
python3 scripts/cli.py cases --kind road-stopping --opened-from 2026-01-01 --format geojson
python3 scripts/cli.py cases --kind tenure-review --bbox 169,-45,171,-44
```

There are three kinds:

- `oio`: the Commission's work to put into effect the access conditions of an overseas investment consent.
- `road-stopping`: enquiries put to the Commission about closing a legal road, often an unformed one.
- `tenure-review`: high country pastoral leases divided between farm and conservation land. This is
  history, with the newest opened in 2020.

Cases carry no town or district. Work out the place's latitude and longitude, then use `--near` (latitude
first, 25 km unless `--radius-km` is given) or `--bbox` (west, south, east, north).

## Reading the answer

- Give `latest_data`, the day that the Commission dated the snapshot. It can be many months old, so say
  "active when the Commission published on 3 June 2026", not "active now".
- `closed` means that the Commission's work ended. It does **not** say that access was gained, a condition
  was met or a road was stopped. For a stopping decision see the council or the New Zealand Gazette.
- In the June 2026 snapshot all published road stopping enquiries were closed. An empty answer never
  shows that no stopping is proposed.
- `approx_lat` and `approx_lon` are one rounded point per case, not a boundary.
- `land_types` and `destinations` are the source's tick boxes and are often blank. ULR is unformed legal
  road and PCA is public conservation area.
- `oio_consent_numbers` comes from the case title. Other OIO case titles are left out, because they can name
  applicants, and the source withholds road stopping titles.
- `partial` is true when `--limit` cut the list or `skipped` names unreadable cases.
- Exit 2 is a bad filter, 4 blocked, 5 network failure, 6 changed format.

Data is CC BY 4.0. Credit the Outdoor Access Commission. See [source notes](references/source-notes.md).
