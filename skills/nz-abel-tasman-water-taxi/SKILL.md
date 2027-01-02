---
name: nz-abel-tasman-water-taxi
description: "Look up New Zealand Abel Tasman AquaTaxi summer and winter timetable rows for Marahau, Kaiteriteri and individual bays, including Torrent Bay restrictions and the advertised one-way starting fare. No through journeys, trip planning, bookings or live departures."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "tasman"
  thecolab.category: "transport"
  thecolab.source_owner: "Marahau Water Taxis Ltd (Abel Tasman AquaTaxi)"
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
  thecolab.source_url: "https://aquataxi.co.nz/trips/water-taxi/"
  thecolab.allowed_domains: "aquataxi.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Abel Tasman AquaTaxi

Read one published season in both directions from the operator's
[one-way fare and timetable](https://aquataxi.co.nz/trips/water-taxi/).
Run either command with or without `--json`.

```bash
python3 skills/nz-abel-tasman-water-taxi/scripts/cli.py summer
python3 skills/nz-abel-tasman-water-taxi/scripts/cli.py winter --json
```

- Quote the season heading, direction, stop and restriction. Keep arrival
  labels and combined departure points intact. Times are local to
  Pacific/Auckland (NZST or NZDT). `1200` is printed that way on the page.
- **Read times within a single stop row.** The southbound Awaroa times
  can precede Tōtaranui departures in the same column. Never join rows into
  a sailing, estimate travel times or infer connections. Blanks are null
  (unknown). Include the Torrent Bay footnote even with no times listed.
- The one-way starting price is for the general product. The dollar sign is
  reproduced as displayed. No currency code, specific bay fare or seat
  availability is established. The page has both seasons without paging.
- `meta.latest_data` is the page modification timestamp with source offset.
  The timetable gives no effective year. Retrieval is UTC and current
  service is unverified.
- © Abel Tasman AquaTaxi. The [operator's terms](https://aquataxi.co.nz/terms-and-conditions/)
  reserve the right to cancel or alter services without notice and to change
  times and prices during the season. No open licence was identified.
  See `references/source-notes.md` for parser assumptions.
