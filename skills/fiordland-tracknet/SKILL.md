---
name: fiordland-tracknet
description: "Look up Tracknet summer bus and Kepler shuttle departure times in Fiordland, New Zealand, including Queenstown, Te Anau, Milford Sound, the Divide, Routeburn Shelter and Manapouri. Keep on-demand and connection notes. No winter timetable, seat availability or booking."
license: MIT
compatibility: "Requires Python 3.10+, Pacific/Auckland zone data and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "southland,otago"
  thecolab.category: "transport"
  thecolab.source_owner: "Tracknet Transport"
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
  thecolab.source_url: "https://www.tracknet.net/welcome/summer"
  thecolab.allowed_domains: "www.tracknet.net"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tracknet summer timetable

Use the [operator’s summer timetable](https://www.tracknet.net/welcome/summer)
for scheduled Great Walks season departures. Run from this directory.

```bash
python3 scripts/cli.py --table "Te Anau"
python3 scripts/cli.py --table "Routeburn Shelter"
python3 scripts/cli.py --table Kepler --json
```

Omit `--table` to see all seven tables. Choices are Te Anau, Queenstown,
Divide, Milford Sound, Routeburn Shelter, Kepler and Manapouri. Match
the table name exactly, ignoring case. Any query accepts `--json`.

- Give the summer date range, Pacific/Auckland local time (NZST or NZDT),
  source URL and UTC retrieval time. A future timetable is flagged.
  Expired schedules fail. No winter coverage.
- Use the **from** and **to** fields. Tables group related services.
  The Routeburn Shelter table includes a connecting departure from
  Queenstown. Kepler includes both directions and a Brod Bay ferry.
- Keep each asterisk with its departure. It means on demand only.
  Preserve stopover and connection wording. Tracknet says bookings are
  essential. The timetable cannot confirm seats or that services run.
- Counts cover timed rows, excluding a package link without times.
  The skill does not calculate arrival times, plan routes or book.

Tracknet reserves all rights. Its [policy](https://www.tracknet.net/welcome/policy)
covers travel and booking conditions. No open licence or commercial reuse
permission was identified. Link to the operator. See [source notes](references/source-notes.md).
