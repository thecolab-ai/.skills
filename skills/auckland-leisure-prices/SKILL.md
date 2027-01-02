---
name: auckland-leisure-prices
description: "Look up Auckland Council Pools and Leisure casual prices in New Zealand by centre and activity, including swimming, gym, lessons, venue hire, concession notes and 10-visit passes. Excludes ongoing membership rates, bookings and availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Auckland Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.aucklandleisure.co.nz/prices-and-membership/"
  thecolab.allowed_domains: "www.aucklandleisure.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Leisure Prices

Run from this skill folder. Use part of a centre name, an item (table
heading, fee column or entry name), or both. Matching ignores case and macrons. With
no filters the full [Our casual prices](https://www.aucklandleisure.co.nz/prices-and-membership/)
section is returned.

```bash
python3 scripts/cli.py --centre "Tepid Baths" --item "Adult Swim" --json
python3 scripts/cli.py --centre Otara --item "pool admission"
python3 scripts/cli.py --centre Albany --item "10-visit pass" --json
python3 scripts/cli.py --centre Manurewa --item Babies --json
```

- Report the full centre name, table title, entry conditions, prices and
  associated table note. Several centres share a suburb. A casual swim and
  a pass including spa access can have different prices.
- Preserve NZD units per session, person, hour or pass as shown. Only Free
  means free. A dash or n/a gives no amount. For null prices keep the row
  warning and report the price as unknown. Do not repair malformed amounts,
  infer eligibility or calculate totals.
- The page is undated. Include its URL and UTC retrieval time. Local times
  are Pacific/Auckland. `meta.total` counts matches and `listed` counts
  all casual price rows, including any named in `meta.skipped`. Report
  `skipped_count` and the affected rows when non-zero. Excludes ongoing membership plans and availability.
  See [source notes](references/source-notes.md).

© Auckland Council. The [terms](https://www.aucklandleisure.co.nz/terms-and-conditions)
link to separate programme, venue hire, membership and 10-visit pass rules.
No open licence or commercial reuse grant was identified on those pages.
Credit the council and check permission before republication or commercial
reuse. MIT covers the code.
