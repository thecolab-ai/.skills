---
name: auckland-paradice-prices
description: "Check Paradice public prices in Auckland, New Zealand for ice skating, laser tag, mini golf and escape rooms at Avondale and Botany. Includes family, group and unlimited play wording. No parties, timetables, bookings or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Paradice Limited"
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
  thecolab.source_url: "https://www.paradice.co.nz/ice-skating-avondale/"
  thecolab.allowed_domains: "www.paradice.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Paradice prices

Run from this skill directory. Select one location and activity per request.

```bash
python3 scripts/cli.py avondale skating
python3 scripts/cli.py botany laser --json
python3 scripts/cli.py botany golf
python3 scripts/cli.py botany escape --json
```

Venue and activity names ignore case. Quoted activity names such as
`"ice skating"`, `"laser tag"`, `"mini golf"` and `"escape rooms"` also work.
Both `avondale` and `botany` list `skating` and `laser`. Only Botany lists
`golf` and `escape`. Return NZD prices with the option, basis, conditions
and notes intact. Preserve “From” amounts and distinguish own skates from
hire, unlimited night offers from individual games and group minimums from
ordinary prices. The escape room team wording differs from the first price
band. Solo participation is unknown.

Include the page URL, page modification and UTC retrieval times. Times of
day are Pacific/Auckland. `total` counts public price entries on one page.
Report `returned` verified rates and name any skipped options from
`meta.skipped` with `skipped_count`. Their prices are unknown.
A page edit does not establish a price effective date. Flag possible stale
rates. No party prices, add-ons, opening hours, session timetable, stock,
availability, bookings, price calculations or safety advice.

[Paradice terms](https://www.paradice.co.nz/terms-and-conditions/) cover
participation and bookings and restrict copying escape room experiences.
No open or commercial data reuse permission was found. MIT covers the code.
See [source notes](references/source-notes.md).
