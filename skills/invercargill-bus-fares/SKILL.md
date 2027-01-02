---
name: invercargill-bus-fares
description: "Read Invercargill BusSmart city and school bus fares in New Zealand, comparing Bee Card and cash, transfer conditions and dated Hop on Saturdays trial exceptions. No route planning, live departures or payments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "southland"
  thecolab.place: "invercargill"
  thecolab.category: "transport"
  thecolab.source_owner: "Invercargill City Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.icc.govt.nz/services/buses/02-bus-fares"
  thecolab.allowed_domains: "www.icc.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Invercargill Bus Fares

Run from this directory. The council refuses some cloud servers with
HTTP 405. Use a home connection. Each command waits seven seconds between
pages. Allow at least seven seconds between runs per [robots.txt](https://www.icc.govt.nz/robots.txt).

```bash
python3 scripts/cli.py
python3 scripts/cli.py --json
```

Return both the [city and school fares](https://www.icc.govt.nz/services/buses/02-bus-fares)
and [Hop on Saturdays](https://www.icc.govt.nz/services/buses/hop-on-saturdays).
Check the specific trial date first. Keep no-service holidays distinct
from free travel and do not extend the trial beyond its dates. For regular
fares include the payment method, relevant off-peak and transfer conditions.
No live operations, individual eligibility, payment or trip calculations.

JSON contains two sections, each with its own URL, scope, conditions and
rows. The Saturday section also includes `faq` with the council's published
answers about visitors, repeat trips, routes, timetables and Motu Move when
available. Use these only within the listed trial period. The total counts
readable rows across both tables. Prices are NZD. Trial dates
are local to Pacific/Auckland. The council gives no table update date.
Keep the UTC retrieval time and any warning that the trial has ended.
Report the warning and any `skipped` entries. Treat a skipped group or date
as unknown, even when the general trial wording says travel is free.
Invalid commands exit 2, refusals 4, network failures 5 and unverified
tables 6. Either source failing invalidates the combined lookup.

© Invercargill City Council. [Council terms](https://www.icc.govt.nz/terms-conditions)
allow copying, printing and downloading council documents. Separate image
restrictions apply. Keep attribution and copyright. See [source notes](references/source-notes.md).
