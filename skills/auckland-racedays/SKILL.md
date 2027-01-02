---
name: auckland-racedays
description: "Find Auckland, New Zealand race days at Ellerslie Racecourse and Pukekohe Park and look up a meeting’s advertised gate or grandstand opening and first race start. No odds, betting, entries, ticket sales or live racing status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Auckland Thoroughbred Racing"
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
  thecolab.source_url: "https://www.aucklandracing.co.nz/racedays-events/"
  thecolab.allowed_domains: "www.aucklandracing.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland race days

Use the [Auckland Thoroughbred Racing calendar](https://www.aucklandracing.co.nz/racedays-events/)
for published meetings today and later in Pacific/Auckland time. Run from the repository root.

```bash
python3 skills/auckland-racedays/scripts/cli.py --venue pukekohe
python3 skills/auckland-racedays/scripts/cli.py --date 2027-01-17
python3 skills/auckland-racedays/scripts/cli.py --date 2027-07-14 --json
```

Omit `--venue` for both courses or select `ellerslie` or `pukekohe`.
For opening and first race times, pass one listed date as YYYY-MM-DD.
Replace past example dates with ones from the current calendar. Keep the
opening label as published. A grandstand opening does not establish a gate
opening time. All times are approximate and subject to change.

JSON contains `results` and `meta` with source links, UTC retrieval time,
the latest returned meeting date (`latest_data`), total calendar cards and
returned count. Paging covers the single calendar page. Treat coverage as
partial because update date, omitted events and cancellations are unknown.
No match or invalid input exits 2. A block or rate limit exits 4, network
failure 5, stale or inconsistent listings 6. Report these as unknown.

© Auckland Thoroughbred Racing Inc. Its [legal page](https://www.aucklandracing.co.nz/legal/)
disclaims control over linked sites and lists separate purchase and attendance
conditions. No open licence or commercial reuse grant was identified. Link
to the event and check permissions before redistributing source content.
See [source notes](references/source-notes.md) for parsing details.
