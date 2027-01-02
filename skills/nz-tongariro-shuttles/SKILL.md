---
name: nz-tongariro-shuttles
description: "Compare New Zealand Tongariro Alpine Crossing shuttle times from National Park and returns from Ketetahi on Ruapehu Mountain Transport’s Summer and Timetable pages. Show conflicting days, fares, age bands and conditions. No live departures, track status or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "manawatu-whanganui"
  thecolab.place: "ruapehu"
  thecolab.category: "transport"
  thecolab.source_owner: "Ruapehu Mountain Transport"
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
  thecolab.source_url: "https://www.ruapehumountaintransport.co.nz/summer"
  thecolab.allowed_domains: "www.ruapehumountaintransport.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tongariro Alpine Crossing shuttle

From this directory, read both schedules from Ruapehu Mountain Transport.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --json
```

**Check for conflicts.** When verified, [Summer](https://www.ruapehumountaintransport.co.nz/summer) listed daily service while [Timetable](https://www.ruapehumountaintransport.co.nz/timetable) listed Friday through Sunday. Both include public holidays except Christmas Day. Departure and return times differed too. The comparison also checks return booking terms. If `meta.schedule_conflict` is true, report both sets with links and tell the reader that service is unconfirmed. Never select one by page date or combine outbound and return times across pages.

Keep service days, exceptions, stop names, local times (Pacific/Auckland) and return booking note together. Only Summer lists NZD fares, age bands and selected conditions. Include these with the walk reservation requirement, minimum numbers, listed ticket purchase locations, fees and cancellation terms. No fare inferred for younger children. No date-specific operations, walking conditions, track status, other operators, availability or transactions.

Three unpaged requests include the [sitemap](https://www.ruapehumountaintransport.co.nz/sitemap.xml). Each result has a page modification date, zone unspecified. `latest_data` is the latest edit across the two, retrieval is UTC. Effective seasons unknown. Failure of either page fails the lookup. Report `meta.warning` and any `skipped_rows` and `skipped_count`. When individual times are skipped, the comparison is incomplete and first or last departures are unconfirmed. Invalid arguments exit 2, access limits 4, network failures 5 and unverifiable data 6.

© Ruapehu Mountain Transport. Terms and conditions on the [Summer page](https://www.ruapehumountaintransport.co.nz/summer) cover transport and bookings. No open licence found. Check permission for commercial use or republication.

See [source notes](references/source-notes.md). JSON uses `scripts/provenance.py`. Check with `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.

Robots.txt excludes /search and /api/, which this lookup does not use.
