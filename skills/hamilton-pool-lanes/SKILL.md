---
name: hamilton-pool-lanes
description: "Check Hamilton Pools lane availability in New Zealand by local date, time and pool at Waterworld or Gallagher Aquatic Centre. Returns published spaces left, including zero. No bookings, closure decisions or access guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "hamilton"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Hamilton City Council via Jonas Leisure"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://hamcc.jonasleisure.co.nz/ResourceAvailability"
  thecolab.allowed_domains: "hamcc.jonasleisure.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hamilton pool lanes

Read the Hamilton Pools lane availability timetable for Waterworld or
Gallagher Aquatic Centre. Run from this directory. All queries accept
`--json`.

```bash
python3 scripts/cli.py waterworld --time 06:00
python3 scripts/cli.py gallagher --date tomorrow --json
python3 scripts/cli.py waterworld --pool "50m Pool" --time 12:00 --json
```

- `--date` accepts today (default), tomorrow or a YYYY-MM-DD in the seven
  published days. Use Pacific/Auckland for dates and times, including
  daylight saving. The first date is the site's NZ day.
- Omit `--pool` for all pools at the centre. Match a returned pool name
  exactly, ignoring case. `--time HH:MM` selects a published 24-hour
  local start time. No match means no listed slot for that time.
- Give the centre, pool, date, time and **spaces left** as shown in the
  lane availability popup. Do not equate that count with physical lanes,
  swimmer capacity or a particular lane length. A published zero gives
  no reason. The table cannot confirm closure, opening hours, access,
  booking availability or that a space will still be free.
- Quote the source URL, copyright, source timestamp (`latest_data` from
  Data retrieved) and UTC fetch time. Report `returned` slots. When
  `partial`, name and count `skipped`. Each unreadable group, pool or
  slot counts as one skipped item in `total`. Its availability is unknown.
  One unpaged table per centre. No login or booking.

[Hamilton City Council terms](https://hamilton.govt.nz/terms-of-use/)
allow personal, informational and non-commercial use with the source
and copyright acknowledged. Other use requires permission. The portal
credits Jonas Leisure. Respect third-party rights.

See [source notes](references/source-notes.md).
