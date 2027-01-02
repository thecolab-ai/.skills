---
name: act-public-facilities
description: "Locate ACT public toilets, drinking fountains and barbecues in Canberra, Australia by suburb or map box. Includes listed toilet access hours, accessibility fields, fountain dog bowls and barbecue types. No live availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "ACT Government"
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
  thecolab.source_url: "https://www.data.act.gov.au/d/5ba7-2j7e"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT public facilities

Run one ACT Government inventory lookup at a time.

```bash
python3 skills/act-public-facilities/scripts/cli.py toilets --suburb Belconnen
python3 skills/act-public-facilities/scripts/cli.py fountains --suburb Macquarie --json
python3 skills/act-public-facilities/scripts/cli.py barbecues --bbox 149.06,-35.42,149.08,-35.40 --format geojson
```

- Omit filters for the full selected inventory. Suburbs match exact labels ignoring case, including suffixes like `(RURAL DISTRICT)`. The optional WGS84 box includes points on its boundary and intersects with the suburb filter. Order is west, south, east, north in degrees.
- Give the source, UTC inventory update, retrieval time and individual edit dates. Report the operational state, including inactive assets, alongside the exact access text. Toilet hours follow Canberra local time (AEST or AEDT during daylight saving). Some require sports bookings or keys, or exclude public access.
- Preserve missing fields as unknown and tap codes as printed. An active record cannot establish current opening, accessibility, drinking water quality, equipment condition or permission to light fires. Records may be years old and exclude other owners. See [source notes](references/source-notes.md).
- Credit © Australian Capital Territory for these filtered and reformatted data. [Barbecues](https://www.data.act.gov.au/d/qxhv-bxbv) specify [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Toilets](https://www.data.act.gov.au/d/5ba7-2j7e) and [drinking fountains](https://www.data.act.gov.au/d/xfiz-thuk) list no separate licence. [ACT copyright](https://www.act.gov.au/copyright) generally permits reuse of its website content under CC BY 4.0 with exceptions including third-party material.

The ACT data portal’s robots.txt asks for one second between requests.
