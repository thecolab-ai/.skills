---
name: coffs-harbour-airport-flights
description: "Check Coffs Harbour Airport (CFS) arrivals and departures in NSW, Australia, by flight number, codeshare or scheduled date. Lists scheduled and estimated times, cities, remarks, gates and baggage carousels in the rolling board. No booking or flight tracking."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "coffs-harbour"
  thecolab.category: "transport"
  thecolab.source_owner: "Coffs Harbour Airport"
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
  thecolab.source_url: "https://www.coffsharbourairport.com.au/arrivals-departures/"
  thecolab.allowed_domains: "www.coffsharbourairport.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Coffs Harbour Airport flights

Use the [CFS board](https://www.coffsharbourairport.com.au/arrivals-departures/)
for scheduled and estimated times and listed remarks at Coffs Harbour, NSW.

```bash
python3 skills/coffs-harbour-airport-flights/scripts/cli.py arrivals --json
python3 skills/coffs-harbour-airport-flights/scripts/cli.py departures
```

Optional `--flight` matches a full flight number or codeshare, including airline
prefix. Spaces, quotes and dashes are ignored. Optional `--date YYYY-MM-DD` selects the local scheduled
date. Both filters apply within one rolling [feed](https://www.coffsharbourairport.com.au/flights.php).
An absent flight has unknown status. Never infer cancellation from a missing
flight, or on-time service from an empty remark or matching estimate.

Times and `meta.time_window` use Australia/Sydney local time (AEST or AEDT).
The feed date in `meta.latest_data` is separate from the UTC retrieval time.
Actual refresh time is unknown. Results include any gate, carousel and codeshare
details from the feed even when the visible board omits them. Where supplied,
`scheduled_boarding_time` is the published boarding schedule. It cannot
confirm that boarding has started. An unreadable boarding time is returned
as unknown while the verified flight details remain available.
Report `meta.skipped_count` and `meta.skipped`
for damaged or repeated rows. No verifiable match on a damaged board exits 6. Missing values
are unknown. This is a partial window, with no paging or guarantee of coverage
for the whole day. No tracking, ticket or booking access.

## Source and reuse

Public GET without login. The [airport privacy policy](https://www.coffsharbourairport.com.au/privacy-policy/)
describes browsing without disclosing personal information. No data licence
or permission for commercial reuse was found. See [source notes](references/source-notes.md).

If the feed still shows a previous date after midnight, treat it as historical and report the warning.
