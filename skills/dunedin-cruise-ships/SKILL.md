---
name: dunedin-cruise-ships
description: "Check New Zealand cruise ship movements for Dunedin and Port Chalmers. Filter Port Otago’s published arrival, berth shift and departure times by local date, vessel or move. No passenger boarding times, live tracking or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "dunedin"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Port Otago Limited"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.portotago.co.nz/marine-and-shipping/shipping-schedule/cruise-ships"
  thecolab.allowed_domains: "www.portotago.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Dunedin cruise ship schedule

Read the [Port Otago schedule](https://www.portotago.co.nz/marine-and-shipping/shipping-schedule/cruise-ships)
and its linked CSV. From the repository root, for example

```bash
python3 skills/dunedin-cruise-ships/scripts/cli.py --move arrival
python3 skills/dunedin-cruise-ships/scripts/cli.py --vessel "Le Soleal" --json
```

- Combine `--date YYYY-MM-DD`, `--vessel` (case-insensitive substring)
  and `--move arrival|shift|departure`. Each filter is optional. No filters
  returns the entire published schedule. Both output modes cover the same
  rows. The example vessel may leave the schedule.
- Missing berths and missing or nonstandard IMO numbers are unknown. The agent
  is the port's printed code. If `meta.partial` is true, report the count and
  skipped rows in `meta.note`. Identical repeats count once. Conflicting
  records for the same vessel, time and move are excluded together.
  Date bounds cover readable movements.
- Keep the printed berth and local 24-hour time with each movement.
  Pacific/Auckland (NZST or NZDT) is assumed for port times. The schedule
  gives no explicit offset. A shift is a separate movement between berths.
  Departures can fall on a different day. Do not infer a passenger terminal,
  boarding time or live sailing status.
- `meta.total` counts published movements, `returned` counts matches. Both files
  cover one unpaginated schedule. `first_date` and `latest_data` are the
  earliest and latest scheduled dates. The port gives no confirmed update
  timestamp and warns that recent changes may be missing. Retrieval is UTC.
- A missing match gives an error. Future calls can change or disappear.
  The lookup cannot establish that no ships will visit on a date.

Copyright Port Otago Limited, all rights reserved.
[Policies and notices](https://www.portotago.co.nz/marine-and-shipping/policies-and-notices)
link the terms of trade. No open licence for the schedule was identified.
Check permission before redistributing or using the data commercially.
See `references/source-notes.md` for the export checks.
