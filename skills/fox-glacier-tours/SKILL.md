---
name: fox-glacier-tours
description: "Look up Fox Glacier Guiding tour prices in NZD, price expiry, departure and check-in times, duration, inclusions, age and group minimums on New Zealand’s West Coast. No live availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "west-coast"
  thecolab.place: "fox-glacier"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Fox Glacier Guiding"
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
  thecolab.source_url: "https://www.foxguides.co.nz/experiences-sitemap.xml"
  thecolab.allowed_domains: "www.foxguides.co.nz,www.sitemaps.org"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Fox Glacier Guiding tour details

From the skill folder, list English tour pages or pass a slug or unique phrase from the tour name.
Use whole words in order. If a phrase matches several tours, use one of the returned slugs.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py flying-fox-heli-hike
python3 scripts/cli.py "Flying Fox" --json
python3 scripts/cli.py browne-fox-overnight-heli-trek --json
```

- The [experience sitemap](https://www.foxguides.co.nz/experiences-sitemap.xml) can contain old pages. Only a detail lookup checks price expiry. An expired offer carries a historical price warning. Current prices and hours are then unknown.
- Quote the price text in NZD including GST, party size and ages, validity date, duration, check-in, any seasonal wording and the group minimum note together. A minimum for the trip can differ from the size of one party.
- `what_we_provide` is the operator’s list of inclusions. A null value means unknown. Keep it separate from packing instructions.
- Times are local to Fox Glacier, New Zealand (NZST or NZDT). Give the page URL and modification date, UTC retrieval time, and any directory omissions. No live departures, availability, suitability assessment or booking. Link to the operator for changes and full restrictions.
- See [source notes](references/source-notes.md) for coverage and errors.

© Fox Glacier Guides. All rights reserved. The [booking terms](https://www.foxguides.co.nz/terms-and-conditions/)
state prices include GST and may change at any time. No public reuse licence identified.
For GPTBot and other named crawlers, [robots.txt](https://www.foxguides.co.nz/robots.txt) disallows automated access to this path. Check that your use is allowed.
