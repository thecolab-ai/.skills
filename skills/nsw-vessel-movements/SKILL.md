---
name: nsw-vessel-movements
description: "Check Australian commercial ship arrivals, departures and berth shifts on daily NSW port boards for Newcastle, Port Kembla, Yamba, Eden and Botany. Filter by day, vessel or move. Excludes real-time tracking, navigation and long-range cruise itineraries."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Port Authority of New South Wales"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.portauthoritynsw.com.au/port-operations/newcastle-harbour/newcastle-harbour-daily-vessel-movements"
  thecolab.allowed_domains: "www.portauthoritynsw.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW daily vessel movements

Check a single [Port Authority daily board](https://www.portauthoritynsw.com.au/port-operations/newcastle-harbour/newcastle-harbour-daily-vessel-movements) with Python 3.10+ and Australia/Sydney time zone data.

```bash
python3 skills/nsw-vessel-movements/scripts/cli.py newcastle --date tomorrow --move arrival --json
python3 skills/nsw-vessel-movements/scripts/cli.py kembla --move shift
```

Choose `newcastle`, `kembla`, `yamba`, `eden` or `botany`. Combine `--vessel` (case-insensitive name fragment), `--date` (today, tomorrow or YYYY-MM-DD) and `--move` (arrival, departure or shift). Without filters the result covers the selected board. A shift is a movement between berths. A day or port may have no matching listing. Sydney Harbour and long-range cruise schedules are outside coverage.

Report the printed date and time, vessel, movement, origin, destination, board link and UTC retrieval time. Keep these limits visible.

- The board omits year, time zone and refresh timestamp. The skill infers year from nearby dates and assumes Australia/Sydney wall time including daylight saving. Never infer an exact UTC instant. A blank port or berth is unknown. Keep Expected and In port as published. An arrival need not be a docking time. Botany arrival times refer to its pilot boarding ground.
- Times may change. Listings may repeat during the OnePort transition. Some Eden movements may be withheld. Avoid inferring actual position, public access, vessel counts or safe navigation from the schedule.
- JSON `results` contains matching movements. `meta` gives the total entries, match count, printed first and last times, source URL and coverage. A board with no entries exits 6, because the port shows no notice that would confirm it. Exit 2 means invalid input or no match on a populated board, 3 missing time zone, 4 blocked, 5 network failure and 6 unverifiable board.

Port Authority of NSW retains copyright. The [terms](https://www.portauthoritynsw.com.au/terms-use) require prior written permission to copy, adapt, reproduce, store, publish or commercialise information outside expressly authorised uses. See the [copyright and disclaimer](https://www.portauthoritynsw.com.au/legal/copyright-and-disclaimer) for statutory exceptions and the [source notes](references/source-notes.md) for parsing limits.

The Port Authority’s robots.txt excludes /search. This lookup reads the movement board directly.
