---
name: qld-cairns-mackay-flights
description: "Check Australian flight arrivals and departures at Cairns (CNS) and Mackay (MKY) airports in Queensland. Look up public status, scheduled, estimated and actual times, codeshares, terminals, gates and baggage carousels. Current board only, no complete timetable, bookings or tracking outside these airports."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "transport"
  thecolab.source_owner: "North Queensland Airports"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://flights.nqa.au/v1/flights"
  thecolab.allowed_domains: "flights.nqa.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Cairns and Mackay flights

Use `scripts/cli.py` to read the public [Cairns](https://fid.cairnsairport.com.au/)
or [Mackay](https://fid.mackayairport.com.au/) board. Choose CNS or MKY and
arrivals or departures. Add `--flight` with a full operating or codeshare
number (no spaces) and `--date YYYY-MM-DD` for a scheduled local date.
A specific flight may disappear as the board rolls forward.

```bash
python3 skills/qld-cairns-mackay-flights/scripts/cli.py departures --airport CNS --json
python3 skills/qld-cairns-mackay-flights/scripts/cli.py arrivals --airport MKY --json
python3 skills/qld-cairns-mackay-flights/scripts/cli.py arrivals --airport MKY --flight NZ7450
```

- Report the scheduled date with each time. Queensland uses AEST (UTC+10)
  year round. The default spans all listed dates from local today. The feed
  can omit earlier flights today or show only part of a future day.
- `port` is the other end of the flight. Gate and arrival baggage numbers
  use the boards' display format. Codeshares appear on the operating row.
  Quote `public_status` as supplied. Nulls mean unknown. Avoid inferring
  punctuality, cancellation or boarding from times or absent entries.
- `meta.latest_data` is the upstream source timestamp, distinct from UTC
  retrieval time. `total` counts matching flights and `paging_complete`
  covers one unpaged feed. Report the partial coverage warning. Times and
  assignments may change.
- Exit 2 means invalid input or no listed match. Blocks exit 4, network
  failures 5 and stale or changed responses 6.

The [Cairns terms](https://www.cairnsairport.com.au/home/terms-of-use/)
and [Mackay terms](https://www.mackayairport.com.au/home/terms-of-use/)
protect content and restrict copying and redistribution. They prohibit
using extraction tools to gain unauthorised access. No open licence or
commercial reuse rights are assumed. Use only as permitted. This makes one
request to the public board feed and returns only public passenger fields.

See [source notes](references/source-notes.md) for parsing and test details.
