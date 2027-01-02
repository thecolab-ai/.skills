---
name: casey-bin-days
description: "Check City of Casey bin collection weekdays in Melbourne, Victoria, Australia by map point or suburb. Find recycling, food and garden organics (FOGO) and glass week labels by collection zone. No address search, pickup dates or holiday changes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "casey"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "City of Casey"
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
  thecolab.source_url: "https://data.casey.vic.gov.au/explore/dataset/waste-collection-area/"
  thecolab.allowed_domains: "data.casey.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Casey bin days

Use the [City of Casey waste collection areas](https://data.casey.vic.gov.au/explore/dataset/waste-collection-area/).
Run in this skill directory.

```bash
python3 scripts/cli.py --point 145.34153,-38.03909
python3 scripts/cli.py --suburb berwick --json
```

- Supply a WGS84 map point in decimal degrees, longitude first, or
  an exact suburb name ignoring case. The council portal receives the
  point or suburb. No street address or property lookup.
- Report all matching schedules and the number of mapped areas.
  A suburb can span several zones. A point on a boundary may have
  multiple matches. Never select one of several possibilities.
- Keep the weekday and council recycling, food and garden organics
  (FOGO) and glass week labels together. Weeks are cycle labels.
  Never infer pickup dates, eligibility, holiday changes or disruptions.
  Weekdays use Australia/Melbourne (AEST or AEDT).
- Include council source URL, layer processing and retrieval times
  (UTC). No schedule effective date is provided.

Credit City of Casey. The dataset lists CC BY 3. Selected records are
grouped by suburb, postcode and zone. robots.txt disallows automated access to this path; check that your use is allowed.
See `references/source-notes.md`.
