---
name: invercargill-parking
description: "Look up Invercargill CBD parking in New Zealand. Read council Zone 1 paid hours, parking rates and free minutes conditions, off-street car park payment rules and zone fees. No live spaces, fee calculations or payments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "southland"
  thecolab.place: "invercargill"
  thecolab.category: "transport"
  thecolab.source_owner: "Invercargill City Council"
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
  thecolab.source_url: "https://www.icc.govt.nz/services/parking/parking-in-the-city"
  thecolab.allowed_domains: "www.icc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Invercargill CBD parking

Read the [city parking page](https://www.icc.govt.nz/services/parking/parking-in-the-city)
from this directory. The site refuses some cloud servers with HTTP 405.
Run from a home connection. Leave at least seven seconds between requests
per [robots.txt](https://www.icc.govt.nz/robots.txt).

```bash
python3 scripts/cli.py street
python3 scripts/cli.py lots --json
```

Both commands accept `--json`. Preserve the source URL and UTC retrieval
time. The council gives no effective date. Currency is NZD and times are
local to Pacific/Auckland. Each command returns two tables with column
headings, rows and any notes. Totals cover only those tables.

- For marked P$ Zone 1 on-street parks, report paid hours together with the
  daily price bands and both conditions. Keep the registration requirement,
  minimum charge and app fee caveat. Rates labelled per hour are hourly.
- For off-street parking, keep the payment table and the council charge
  table separate. Names differ between them. Preserve starred height
  restrictions, level exceptions, minimums and caps printed in address
  cells. Private operators' prices are unknown.
- The page cannot confirm availability, current signs, private charges,
  a trip total or whether a building is open. No payment or registration.

[Council terms](https://www.icc.govt.nz/terms-conditions) allow copying,
printing or downloading council documents. Images have separate restrictions
and are excluded. Credit Invercargill City Council and retain its copyright.
See [source notes](references/source-notes.md) for coverage and errors.
