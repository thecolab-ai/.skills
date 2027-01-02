---
name: nz-scenic-trains
description: "Look up New Zealand scenic train timetables for the Northern Explorer, Coastal Pacific and TranzAlpine. Use for scheduled station arrival and departure times in both directions, running days and seasonal or holiday exceptions. No live running status, fares, seat availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "KiwiRail Holdings Limited (Great Journeys New Zealand)"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.greatjourneysnz.com/scenic-trains/train-timetables/"
  thecolab.allowed_domains: "www.greatjourneysnz.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ scenic train timetables

Run the command for one route. Append `--json` to any command for the
`meta` and `results` envelope.

```bash
python3 skills/nz-scenic-trains/scripts/cli.py northern-explorer
python3 skills/nz-scenic-trains/scripts/cli.py coastal-pacific --json
python3 skills/nz-scenic-trains/scripts/cli.py tranzalpine --json
```

- Report the relevant running days, seasonal limits and exceptions from
  `operating_notes` alongside the station times. Each direction has its own
  ordered stops. Times are local 24-hour Pacific/Auckland (NZST or NZDT).
  Null arrival at the origin and null departure at the terminus mean inapplicable.
- These are published schedules. A timetable does not confirm service on a
  specific date, disruption status or available seats. The route pages do
  not give a last-update date. Freshness is unknown and retrieval time is UTC.
- One public route page contains both directions without pagination.
  The [timetable overview](https://www.greatjourneysnz.com/scenic-trains/train-timetables/)
  can omit exceptions shown on individual pages. Cite the route URL in `meta`.
  Missing or inconsistent directions, times or running days fail the lookup.
- [KiwiRail website terms](https://www.greatjourneysnz.com/terms-and-conditions/)
  limit use to personal purposes. KiwiRail or its licensors hold the rights.
  Reuse requires prior written consent except as permitted by the Copyright
  Act 1994. The terms direct commercial enquiries to the KiwiRail brand site.
  The fixture models the page structure with synthetic times and text.

See `references/source-notes.md` for source fields and parsing assumptions.
