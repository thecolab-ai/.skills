---
name: nz-skyline-hours
description: "Check today's published hours in New Zealand for the Skyline Queenstown and Rotorua gondola, luge, mountain biking, dining and other attractions. Includes closure notes on today's cards. No future schedules, wait times, bookings or confirmed live status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago,bay-of-plenty"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Skyline Enterprises Limited"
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
  thecolab.source_url: "https://rotorua.skyline.co.nz/opening-hours/"
  thecolab.allowed_domains: "rotorua.skyline.co.nz,queenstown.skyline.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Skyline opening hours today

Run in the skill folder. No authentication required.

```bash
python3 scripts/cli.py queenstown
python3 scripts/cli.py rotorua --json
```

Read all attraction cards from the selected park's Today panel. Keep
`published_hours` and the notice together. A Closed `page_badge` can
appear before opening even on operating days. Badges may be cached.
Use the full hours text for special closures and booking requirements.
Do not infer live operation or available places. Queenstown's closing
times have specific meanings including last boarding and last seating.

Hours are shown verbatim in Pacific/Auckland time, including overnight
ranges. `latest_data` is the park's weekday, day and month. `local_date`
is the NZ date of the cards. If yesterday’s board is still displayed,
report it as historical only. Retrieval is UTC and update time unknown.
Results count just the cards in this panel. If `partial`, give the
`skipped_count` and names in `skipped`. Treat those hours as unknown. The
extended calendar, other park notices and future dates are outside scope.

[Queenstown terms](https://queenstown.skyline.co.nz/terms-and-conditions/)
allow timetable changes without notice.
[Rotorua terms](https://rotorua.skyline.co.nz/terms-and-conditions/)
warn that operation can change at short notice with weather. Copyright
Skyline Enterprises Limited. No open licence or commercial reuse grant
found. MIT covers the code. See [source notes](references/source-notes.md).
