---
name: tas-power-outages
description: "Find power outages listed by TasNetworks in Tasmania, Australia, by suburb, region, postcode or map area. Returns affected customer counts, cause, updates and estimated restoration wording. No individual address status, future works calendar or outage reporting."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "TasNetworks"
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
  thecolab.source_url: "https://www.tasnetworks.com.au/outages"
  thecolab.allowed_domains: "www.tasnetworks.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# TasNetworks power outages

```bash
python3 skills/tas-power-outages/scripts/cli.py --json
python3 skills/tas-power-outages/scripts/cli.py --postcode 7255
python3 skills/tas-power-outages/scripts/cli.py --area South --json
python3 skills/tas-power-outages/scripts/cli.py --bbox 143,-44,149,-39 --format geojson
```

- Start with the unfiltered list. Choose a listed postcode or a substring of
  a suburb or region. Filters combine locally and the example areas may have
  no matches later. Missing notices cannot confirm normal service.
- Quote the latest notice update and exact restoration wording. Times are local
  to Tasmania (Australia/Hobart, AEST or AEDT). Preserve supplied UTC offsets.
  Check-back times indicate when to seek an update. Leave estimates undated
  when TasNetworks gives only a weekday or time.
- The [outage board](https://www.tasnetworks.com.au/outages) includes some
  maintenance and warns of approximate coverage and delays. No account,
  reporting or follow-up subscriptions. No confirmation for an individual address.
- `--bbox` uses inclusive containment of published centres in WGS84
  west,south,east,north degrees. This misses outlines crossing the box
  with centres outside it. GeoJSON uses longitude first. Missing centres
  give null geometry without a box and are counted separately when excluded.
- [TasNetworks disclaimer](https://www.tasnetworks.com.au/disclaimer)
  retains copyright except third-party marks or information used with permission,
  and disclaims liability for incomplete, incorrect or misleading information.
  See [source notes](references/source-notes.md).
