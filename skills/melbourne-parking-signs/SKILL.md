---
name: melbourne-parking-signs
description: "Look up City of Melbourne parking zone sign plates and linked street segments in Victoria, Australia by zone number or street. Returns published restriction codes, days and times from dated inventories. No current permission, prices or occupancy."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "transport"
  thecolab.source_owner: "City of Melbourne"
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
  thecolab.source_url: "https://data.melbourne.vic.gov.au/explore/dataset/sign-plates-located-in-each-parking-zone/"
  thecolab.allowed_domains: "data.melbourne.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne parking sign plates

Read the City of Melbourne's dated [sign plate inventory](https://data.melbourne.vic.gov.au/explore/dataset/sign-plates-located-in-each-parking-zone/)
and [street segment inventory](https://data.melbourne.vic.gov.au/explore/dataset/parking-zones-linked-to-street-segments/).
Run from this skill folder.

```bash
python3 scripts/cli.py --zone 7981
python3 scripts/cli.py --street 'Grey Street' --json
```

- Supply a parking zone number or the complete on-street name including
  suffix, ignoring case. A street search selects zones. Each matching zone
  includes every linked segment, even on other streets, and every recorded
  plate. A segment may belong to multiple zones.
- Return the codes, days and 24-hour times as published in local
  Australia/Melbourne time (AEST or AEDT). Preserve separate time bands.
  Do not infer the hours of an individual bay, prices, public holiday
  rules or whether parking is permitted. On-site signs can differ.
- A null list means the other dataset lacked matching records. Restrictions
  or street locations are then unknown. The inventory excludes live
  occupancy. Use `melbourne-parking-sensors` for sensor observations.
- State the two processing dates and URLs, UTC retrieval time and number
  of matching zones. Both inventories are read in full. Processing dates
  do not indicate when individual signs were checked.

Credit City of Melbourne under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The CLI groups, joins and filters the two datasets. See
`references/source-notes.md` for checks and limitations.

City of Melbourne robots.txt disallows /api/ including these requests. Check permission before use.
