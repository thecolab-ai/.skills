---
name: au-spirit-of-tasmania
description: "Check Spirit of Tasmania ferry sailings between Geelong and Devonport in Australia. Returns day and night schedules, check-in windows, estimates and status from the rolling two-week board. Excludes prices, tickets, space and bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic,tas"
  thecolab.category: "transport"
  thecolab.source_owner: "TT-Line Company Pty Ltd"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.spiritoftasmania.com.au/sailing-information/sailing-schedule/"
  thecolab.allowed_domains: "www.spiritoftasmania.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Spirit of Tasmania sailing schedule

Read the [operator’s board](https://www.spiritoftasmania.com.au/sailing-information/sailing-schedule/)
for both directions or filter by departure port (Geelong/GEX or Devonport/DPO),
local scheduled departure date (`--date YYYY-MM-DD`) and the operator's
`--period day` or `--period night`. Include the date with every time.

```bash
python3 skills/au-spirit-of-tasmania/scripts/cli.py --from Geelong --json
python3 skills/au-spirit-of-tasmania/scripts/cli.py --from Devonport
python3 skills/au-spirit-of-tasmania/scripts/cli.py --from DPO --period night --json
```

- Results include day and night sailings, even cancelled or past departures.
  Quote the status label, cancellation and delay flags and keep estimates
  separate from schedules. Missing estimates or check-in times are unknown.
- Times use local clocks in Geelong (Australia/Melbourne) and Devonport
  (Australia/Hobart), AEST or AEDT with daylight saving. Overnight arrivals
  may be on a different date or offset.
- Report the inclusive 14-day window, feed generation time (`latest_data`),
  UTC retrieval time and source. `total` counts all listed matches in one
  unpaged response. A missing sailing does not confirm a cancellation.
- When every requested slot is null, report no listed sailings for that
  selection. Service remains unknown. Report any skipped slots in
  the warning. An unreadable slot that could match prevents an empty result.
- Exit 2 means invalid input or a date outside the board, 4 blocked or rate limited, 5
  network failure and 6 malformed feed. Include the warning on boards older than 300 seconds.

[TT-Line terms](https://www.spiritoftasmania.com.au/terms-and-conditions/terms-of-use/)
reserve all rights. Using, copying or distributing site documents, text,
images or graphics requires permission. No commercial reuse grant found.
Information is a guide only, may change without notice and should not be
relied on. See [source notes](references/source-notes.md).
