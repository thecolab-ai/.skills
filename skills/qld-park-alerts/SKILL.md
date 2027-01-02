---
name: qld-park-alerts
description: "Search Queensland, Australia park alerts for track, campground and road closures, works and other notices by park, forest or region. Returns published date ranges and official links. Excludes booking availability and access verdicts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "State of Queensland"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://parks.qld.gov.au/park-alerts"
  thecolab.allowed_domains: "parks.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland park alerts

From the skill folder, read one public index with Python 3.

```bash
python3 scripts/cli.py --park Daintree
python3 scripts/cli.py --region Brisbane --limit 2 --json
```

Search affected park names by case-insensitive substring, or give one exact
region name as listed on the [index](https://parks.qld.gov.au/park-alerts).
Omit both filters to see the newest notices across Queensland. The default
limit is 10 (range 1–250). One notice can cover several regions or parks.

- Report the title, applicable period, affected places and link together.
  A listing can cover future works or just one facility. The index omits
  notice details. Never infer that a park is open, closed throughout or safe.
- Dates are Queensland local (AEST, UTC+10 year-round). `listed_date` is the
  date beside the title. `applies` preserves the separate effective period.
  `latest_data` is the newest listing date in the index, retrieval time is UTC.
- Check `partial` and relay any warning. The page headline and distinct alert
  count can disagree. `paging_complete` covers the single page.
  `total_matches` counts parsed matches before the local limit. `truncated`
  flags omitted matches. No match leaves conditions unknown and exits 2.

© The State of Queensland (Department of the Environment, Tourism, Science and Innovation) 2017–2026.
Alerts and fixtures are filtered extracts. Under the [copyright statement](https://www.detsi.qld.gov.au/help/legal/copyright),
department material is generally CC BY 4.0 with attribution and copyright notice.
Exceptions include logos, images, trade marks and third-party rights.

See [source notes](references/source-notes.md) for cross-checks and test commands.
