---
name: palmerston-north-centrepoint
description: "Read 2027 Centrepoint Theatre show dates and listed ticket prices in Palmerston North, New Zealand, including add-ons, concessions and early bird conditions. No individual sessions, availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "manawatu-whanganui"
  thecolab.place: "palmerston-north"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Centrepoint Theatre"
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
  thecolab.source_url: "https://www.centrepoint.co.nz/2027-season"
  thecolab.allowed_domains: "www.centrepoint.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Centrepoint Theatre, Palmerston North

Run from the skill folder. Each command reads one public page.

```sh
python3 scripts/cli.py season --json
python3 scripts/cli.py add-ons
python3 scripts/cli.py prices --json
```

- [Main season](https://www.centrepoint.co.nz/2027-season) and
  [add-ons](https://www.centrepoint.co.nz/2027-add-ons) give run dates in
  Pacific/Auckland. Runs can include past dates and days without a performance.
  Each result links to the show. No live sessions or seat availability.
- [Ticket prices](https://www.centrepoint.co.nz/ticketing-info-2027) are NZD
  per ticket. Keep General and Space Wars separate. No per-show price inference
  for add-ons, passes or special performances. A null early bird price is unlisted.
  Quote the conditions in `meta.warning` with prices. Early bird applies to
  selected performances only and online fees may apply.

JSON includes the full list and totals for the selected page, source URL,
UTC retrieval time and `latest_data` (the 2027 season). Last update unknown.
Fails after 2027, for an unfamiliar section or a changed, incomplete or
unreachable page. Treat errors as unknown.

© Centrepoint Theatre. [Terms of sale](https://www.centrepoint.co.nz/terms-and-conditions)
allow programme changes and require concession identification when requested.
No open reuse licence found. Read-only public HTML, no ticketing, forms or login.
See [source notes](references/source-notes.md) for parsing assumptions.

Centrepoint robots.txt excludes /search and /api/, which this lookup avoids.
