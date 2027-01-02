---
name: qld-gold-coast-townsville-flights
description: "Check public Gold Coast and Townsville airport arrivals and departures in Queensland, Australia, by flight number or codeshare. Returns scheduled and estimated times, feed status, gate or baggage reclaim. No bookings or flight history."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "transport"
  thecolab.source_owner: "Queensland Airports Limited"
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
  thecolab.source_url: "https://web-data.qldairports.com.au/gcal/data/QALFlights.xml"
  thecolab.allowed_domains: "web-data.qldairports.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gold Coast and Townsville flight boards

Use Python 3.10+ and network access from the skill folder. Select
`OOL` for Gold Coast or `TSV` for Townsville.

```bash
python3 scripts/cli.py --airport OOL --direction arrivals
python3 scripts/cli.py --airport TSV --direction departures --json
```

Omit `--direction` for both. Supply `--flight` with an exact operating
number or codeshare from the listing. Case and spaces are ignored.
One number can be used for more than one leg. Keep direction, port
(origin for arrivals, destination for departures) and date with each match.

- Give scheduled and any estimated times in Queensland time, AEST
  (UTC+10), even for interstate or international flights. Include the
  feed timestamp, UTC retrieval time, airport and source URL.
- Use `public_message` as supplied. A blank is unknown. The website can
  label a flight on time even when the feed has no message. Never infer
  punctuality or completion. Confirm changes with the airline. Reclaim
  is for arrivals and gate is for departures. International at Gold Coast
  is an area label.
- Report `returned` versus `total` public listings. The snapshot has no
  guaranteed time horizon. A miss does not establish a cancellation.
  Disclose `partial` and every skipped entry. A feed over ten minutes
  old carries a warning. See [source notes](references/source-notes.md).

For personal use only. [Gold Coast terms](https://www.goldcoastairport.com.au/Terms---Conditions)
and [Townsville terms](https://www.townsvilleairport.com.au/Terms---Conditions)
allow downloading extracts for personal use. They restrict modification,
reproduction, public communication and commercial use. Respect the
airport and licensors' rights. No live flight data is bundled.
