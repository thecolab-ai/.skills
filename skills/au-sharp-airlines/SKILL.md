---
name: au-sharp-airlines
description: "Look up Australian regional Sharp Airlines timetables by route for Flinders Island, King Island and Mildura. Includes seasonal operating days and exceptions. No live status or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic,tas"
  thecolab.category: "transport"
  thecolab.source_owner: "Sharp Airlines"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://sharpairlines.com.au/timetables"
  thecolab.allowed_domains: "sharpairlines.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sharp Airlines regional timetables

Use for the published route schedule in both directions. Each result is one
dated period, including earlier periods still shown. Times are local to each
airport in 24-hour HH:MM. Tasmania uses Australia/Hobart, Essendon and Mildura
use Australia/Melbourne and Adelaide uses Australia/Adelaide. All observe daylight
saving. Mildura is 30 minutes ahead of Adelaide.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --route BWT-KNS
python3 scripts/cli.py --route ADL-MQL --json
```

Use either order and codes or names, e.g. `--route "King Island to Burnie"`.
Each match retains both directions. Published codes include MEB-FLS, LST-FLS, MEB-KNS, LST-KNS,
BWT-KNS and ADL-MQL. MEB is Essendon, LST Launceston, BWT Burnie,
KNS King Island, FLS Flinders Island, ADL Adelaide and MQL Mildura.

Read `exceptions`, `route_notes` and `meta.general_notes` with every row.
`weekly` days are subject to cancellations and time changes. Days in
`selected_dates_only` apply only on the extra dates listed for that period.
Never infer operation outside the stated period. No live status, availability,
booking or itinerary advice. Counts refer to periods on the single page.
Check `meta.skipped_count` and `meta.skipped` for unreadable flights across
the page. A missing row on an incomplete timetable cannot establish no service.
`latest_data` is the airline's “Correct as at” date. Retrieval is UTC.

One read of the [timetable](https://sharpairlines.com.au/timetables).
[Sharp Airlines terms](https://sharpairlines.com.au/terms-and-conditions)
describe fare and carriage conditions. No open reuse licence identified.
The code licence does not cover the timetable. See [source notes](references/source-notes.md).
