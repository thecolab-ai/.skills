---
name: hanmer-connection
description: "Check Hanmer Connection coach times between Christchurch and Hanmer Springs, New Zealand, including intermediate stops, Christchurch Airport conditions and the advertised adult return fare. No seat availability, bookings or dated running status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.category: "transport"
  thecolab.source_owner: "Hanmer Connection"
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
  thecolab.source_url: "https://www.hanmerconnection.co.nz/daily-service"
  thecolab.allowed_domains: "www.hanmerconnection.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hanmer Connection

Run from this skill directory to read the daily Christchurch–Hanmer Springs
coach schedule in both directions.

```sh
python3 scripts/cli.py
python3 scripts/cli.py --stop Airport --json
```

Use a case-insensitive fragment of the printed stop name. To see all
Christchurch stops omit the filter, as the Bus Interchange and Rolleston
Ave labels do not include the city. Read each stop with its direction,
printed local time (Pacific/Auckland) and any conditions. **Stops require
advance selection**. Quote the booking and airport conditions in full.

The [daily service page](https://www.hanmerconnection.co.nz/daily-service)
lists an airport charge per person. The [homepage](https://www.hanmerconnection.co.nz/)
advertises an adult return fare for the service as a whole. Never add
the charge to a fare or imply the headline applies to a particular stop.
No individual quotes, reservations or same-day service checks.

Cite both source URLs and UTC retrieval times where available. Neither
page states an effective date. Holiday service, freshness and availability
are unknown. Give returned and total stop times, skipped entries and any
warnings. A missing fare may leave a partial timetable answer.

© Hanmer Connection. The [terms](https://www.hanmerconnection.co.nz/terms-and-conditions)
state that prices are NZD inclusive of GST and may change. No open licence
or commercial reuse grant identified. MIT applies to the code.
See [source notes](references/source-notes.md).
