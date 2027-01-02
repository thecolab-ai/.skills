---
name: golden-bay-bus
description: "Read Go Bus Golden Bay scheduled stops, departure times, service days and posted NZD bus fares for Nelson, Motueka, Tākaka and Wainui in New Zealand. Includes booking conditions and conflicting FAQ labels. No live status, trip pricing or reservations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "nelson,tasman"
  thecolab.category: "transport"
  thecolab.source_owner: "Go Bus Golden Bay"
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
  thecolab.source_url: "https://gobusgoldenbay.co.nz/timetables/"
  thecolab.allowed_domains: "gobusgoldenbay.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Go Bus Golden Bay

Read the [timetables](https://gobusgoldenbay.co.nz/timetables/) or [fares](https://gobusgoldenbay.co.nz/fares/) together with the [operator FAQ](https://gobusgoldenbay.co.nz/faq/). Run from the skill folder. Omit `--json` for text.

```bash
python3 scripts/cli.py timetable --json
python3 scripts/cli.py fares --json
```

Include the relevant FAQ statements with every answer. Cite both URLs, page modification times and UTC retrieval times. The schedule and fares have no separate effective dates. Current operation and actual prices are unknown.

- Times are local to Pacific/Auckland. Keep direction, service days, double asterisks and booking conditions. Include the Christmas Day exception and the requirement for bookings on all Wainui stops. Count one row per scheduled stop in each direction.
- For reporting time, Nelson Airport bookings or the Nelson to Wainui connection, use the timetable's `faq_arrival`, `faq_airport` and `faq_connection`. For onboard ticket availability and payment, use `faq_onboard` from fares. A null value means the condition could not be verified.
- Retain conflicting stop descriptions. The timetable listed 20 Gladstone Road in Richmond and the FAQ listed 29. Nelson city labels also differ. Leave the boarding point uncertain.
- Prices are NZD including GST. Count nonblank directional cells separately for each table. Empty cells give no price. Keep child rules as written. Never calculate fares or infer free travel from blanks.
- When `partial`, give `skipped_count` and the affected entries from `skipped`. The total covers scheduled stops or directional fares. Skips can also include child rules and FAQ locations.
- Report both sources when they disagree. At verification the FAQ and table differed on Wainui fares from Motueka and Riwaka, and on whether age four is free or half price. Leave those fares unresolved.

© Go Bus Golden Bay. The site footer reserves all rights. No open licence or commercial reuse grant found. Check permission for reuse. No booking or journey search is performed. See [source notes](references/source-notes.md).
