---
name: nz-sounds-air
description: "Check New Zealand Sounds Air flight frequencies and durations across Cook Strait, airport check-in points and opening times, or Picton shuttle pickup locations, cost and booking conditions. No dated departures, seat prices, live gates or reservations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "wellington,marlborough,nelson"
  thecolab.category: "transport"
  thecolab.source_owner: "Sounds Air"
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
  thecolab.source_url: "https://www.soundsair.com/scheduled-flights/"
  thecolab.allowed_domains: "www.soundsair.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sounds Air across Cook Strait

From the repository root, run any command with or without `--json`.

```bash
python3 skills/nz-sounds-air/scripts/cli.py routes
python3 skills/nz-sounds-air/scripts/cli.py airports --json
python3 skills/nz-sounds-air/scripts/cli.py shuttle --bbox 173.99,-41.31,174.02,-41.28 --format geojson
```

- [Routes](https://www.soundsair.com/scheduled-flights/) gives the
  operator's flights per week per route and approximate flight durations.
  The direction split and dated departures are unknown. No fares or seats.
- [Airports](https://www.soundsair.com/travel-Information/airport-guides/)
  gives terminal addresses, published check-in locations and opening times
  relative to departure. Keep opening separate from the final check-in
  cutoff on a ticket. Gates may change.
- [Picton shuttle](https://www.soundsair.com/travel-Information/picton-shuttle/)
  returns pickup names, notes and coordinates. Always include both
  `meta.conditions` with the results. Preserve the per-person one-way cost
  (NZD assumed), pickup lead time and advance booking requirement.
  Omit both optional flags for all points as text. `--bbox west,south,east,north`
  filters locally by inclusive containment in WGS84 decimal degrees.
  `--format geojson` returns a FeatureCollection in longitude, latitude order
  with the same metadata. Empty boxes or unmatched points give errors.

Each command reads one unpaginated, undated guide. Report UTC retrieval
and the URL. Local times are Pacific/Auckland. `total` counts all source
entries and `returned` counts matches. Current operations are unverified.

© Sounds Air. Its [terms and conditions](https://www.soundsair.com/legal/terms-conditions/)
state schedules may change without notice. No open licence was found.
Check permission for redistribution or commercial use. See
`references/source-notes.md` for the parsing limits.
