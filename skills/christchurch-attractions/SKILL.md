---
name: christchurch-attractions
description: "Read Christchurch Attractions ticket prices, child and family terms, seasonal and Christmas hours and durations for the gondola, tram, Avon punting and Botanic Gardens tour in New Zealand. No bookings, packages or live availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Christchurch Attractions (The Wood Scenic Line Limited)"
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
  thecolab.source_url: "https://www.christchurchattractions.nz/"
  thecolab.allowed_domains: "www.christchurchattractions.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Christchurch Attractions

Read one [Christchurch Attractions](https://www.christchurchattractions.nz/)
visitor page from the skill folder. All choices support `--json`.

```bash
python3 scripts/cli.py tram
python3 scripts/cli.py punting --json
```

Also accepts `gondola` and `gardens` (guided Botanic Gardens tour).
Return the activity, source URL, UTC retrieval time, NZD price labels,
age and family conditions, duration and all seasonal and holiday lines.
Counts refer to the ticket groups on one page. Include the page revision
(timestamp with offset). Price effective dates and the year of the
seasonal hours are unknown. Use Pacific/Auckland time.

- For the tram, include the separate Christmas final departure when the
  page lists one; otherwise say it is not listed. Do not
  apply the general last tram rule to calculate a departure.
- For punting, keep the two sites separate. The Antigua Boat Sheds
  season descriptions disagree. Show the conflict and preserve both
  sets of dates. The Worcester Bridge notes include limited opening
  outside the daily season. Keep the check-in and booking wording.
- The gondola duration is an allowance for a visit. Keep the last ride
  down rule. Garden tour hours are separate from public garden access.

No live opening status, availability, bookings, packages or ticket totals.
[Operator terms](https://www.christchurchattractions.nz/terms-and-conditions-2)
state that prices include GST and may change without notice. © The Wood
Scenic Line Limited. All rights reserved. No open licence found. Check
permission for reuse. See [source notes](references/source-notes.md).
