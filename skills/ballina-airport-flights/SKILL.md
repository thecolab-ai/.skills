---
name: ballina-airport-flights
description: "Check Ballina Byron Gateway Airport (BNK) arrivals and departures in New South Wales, Australia, by flight number or codeshare. Returns listed cities, scheduled, estimated and actual local times and boarding times where published. No tracking, confirmed flight status or booking information."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "ballina"
  thecolab.category: "transport"
  thecolab.source_owner: "Ballina Byron Gateway Airport"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://ballinabyronairport.com.au/flight-information/"
  thecolab.allowed_domains: "ballinabyronairport.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ballina Byron Gateway Airport flights

Use the [airport board](https://ballinabyronairport.com.au/flight-information/)
to look up BNK arrivals or departures. Add `--flight` for an exact flight or
codeshare with airline prefix, or `--date YYYY-MM-DD` for the local scheduled
date. The filters can be combined. Spaces and dashes in numbers are optional.

```bash
python3 skills/ballina-airport-flights/scripts/cli.py arrivals --json
python3 skills/ballina-airport-flights/scripts/cli.py departures --flight NZ7498
```

- Report local dates and times in Australia/Sydney (AEST or AEDT).
  Keep the operational date separate from scheduled, estimated and actual times.
  `scheduled_boarding` and `actual_boarding` are separate boarding events.
  If `invalid_times` is present, report the listed actual or boarding
  times as unreadable. The flight's schedule is still shown.
  The source publishes wall times without offsets.
- Preserve listed locations and codeshares. Flights may repeat on different days.
  Missing estimates, gate, status or remark mean unknown. Never infer a status.
- JSON `meta.latest_data` is the airport feed date. The exact refresh time
  is unknown. Include source URL, date and UTC retrieval time.
  `total` counts all matches in one unpaged rolling snapshot including
  flights beyond the website's first ten. Coverage is partial.
- A populated board with only the opposite direction succeeds with a warning.
  Report `skipped_count` and `skipped` for malformed records and duplicate
  flights. If no match can be verified on a damaged board, exit 6.
  A dated board with a matching zero count exits 0 with a warning. Exit 2 means invalid input or no
  listed match within a populated direction (unknown), 4 blocked or
  rate limited, 5 network failure and 6 future, fallback or malformed feed.

The [airport](https://ballinabyronairport.com.au/flight-information/)
attributes flight information to airlines and disclaims accuracy.
Its [privacy policy](https://ballinabyronairport.com.au/support/privacy-policy/)
mentions monitoring for terms breaches. No open licence or commercial reuse
grant was found. See [source notes](references/source-notes.md).

If the feed still shows a previous date after midnight, treat it as historical and report the warning.
