---
name: nz-farmers-markets
description: "Find New Zealand farmers' markets listed by FMNZ by town, venue, weekday or island. Returns member market names, weekly hours, locations and links. Does not cover every NZ market, holiday changes or cancellations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Farmers' Markets New Zealand"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.farmersmarkets.org.nz/find-a-market/"
  thecolab.allowed_domains: "www.farmersmarkets.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# FMNZ farmers' market directory

From the skill folder, run with Python 3 and no key.

```bash
python3 scripts/cli.py --place whangarei --json
python3 scripts/cli.py --day saturday --island south
python3 scripts/cli.py --place Katikati
```

With no filters the CLI lists all FMNZ members on the page. Combine filters
to narrow results. `--place` matches part of a name or venue, ignoring case,
apostrophes and macrons. It does not infer a city from a suburb. Use a full
weekday name and `north` or `south` for the island. Add `--json` for structured
output. No match is an error limited to this member directory.

Preserve the complete `schedule` including seasonal venues and the FMNZ
warning. Weekly times are local (Pacific/Auckland). The page is undated
(`update_date` is null) and retrieval time is UTC. These listings cannot
confirm a particular date, holiday or cancellation. `market_url` is a link
from the directory, not independently checked. See [source notes](references/source-notes.md).

The [directory](https://www.farmersmarkets.org.nz/find-a-market/) states
copyright Farmers Markets New Zealand. No open reuse licence or separate
terms were linked there. Fixtures use trimmed markup with sample values.
