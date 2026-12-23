---
name: vic-powercor-outages
description: "Look up Victoria, Australia electricity outages shown on the CitiPower and Powercor live map by suburb or postcode. Returns customers by town, cause, crew status and estimated restoration in Melbourne time. Excludes other distributors and individual supply checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "public-data"
  thecolab.source_owner: "CitiPower and Powercor Australia"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://s3-ap-southeast-2.amazonaws.com/cppc-outage/outages.json"
  thecolab.allowed_domains: "s3-ap-southeast-2.amazonaws.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# CitiPower and Powercor outages in Victoria

Use the Python 3 CLI with the system Australia/Melbourne time zone database.
It reads the public map feed in one request. Add `--area` followed by an
exact suburb name (case insensitive) or a four-digit postcode to filter.

```bash
python3 skills/vic-powercor-outages/scripts/cli.py
python3 skills/vic-powercor-outages/scripts/cli.py --json
```

- Quote the distributor, town, crew status, cause and reported customer
  count. Each matching order includes all its towns. The order total
  covers them all. For a single suburb use the count on its own row.
- The feed creation time (`meta.latest_data`), start and estimated
  restoration use Melbourne local time including daylight saving.
  Retrieval is UTC. Estimates can differ between towns on the same order.
  Report a missing estimate as unknown and an elapsed estimate as past.
  Neither confirms restoration.
- These are listed outages only. A matching suburb cannot establish supply
  at an address. An empty or unmatched result is unknown. See
  [source details](references/source-notes.md).

The [live outage map](https://www.powercor.com.au/outages/live-outage-map)
states © CitiPower and Powercor Australia. No open licence or commercial
reuse permission was identified. Check permission before redistribution.
The fixture uses the map's field names with synthetic examples.
