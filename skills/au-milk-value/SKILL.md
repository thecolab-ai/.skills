---
name: au-milk-value
description: "Look up Australian wholesale and Oceania weekly commodity milk value (CMV) benchmarks and season averages in AUD per kg of milk solids from the Milk Value Portal. No farmgate offers, forecasts or price calculator."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Australian Dairy Products Federation"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://milkvalue.com.au/australian-dairy-market/milk-values/"
  thecolab.allowed_domains: "milkvalue.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Weekly commodity milk values

Read the [Milk Value Portal chart](https://milkvalue.com.au/australian-dairy-market/milk-values/)
from the skill directory.

```sh
python3 scripts/cli.py --json
python3 scripts/cli.py --weeks 3
python3 scripts/cli.py --week 2026-07-06 --json
```

- Defaults to the latest published week. Use the exact Monday label
  with `--week` and request 1–52 consecutive weeks with `--weeks`,
  ending on that Monday. The full date window must exist. If
  `meta.partial` is true, report `skipped_count` and the Mondays or row
  numbers in `skipped` across the feed. Only verified weeks within the
  window are returned. Exit 6 means the source could not be verified
  or no week in the window was readable.
- Report week, series and AUD per kilogram of milk solids. The first
  two series use Oceania export and Australian wholesale spot prices
  respectively. The last two are the portal's season averages in the
  same order. Past rows show averages as displayed today and may
  include later weeks. Text rounds to cents like the chart. JSON
  keeps the underlying numeric values.
- These are indicators derived from dairy commodities. They cannot
  establish a processor offer, actual farmgate payment or forecast.
  Include the Australian Dairy Products Federation, source URL,
  UTC retrieval time, latest listed Monday and any stale warning.
  The source gives calendar dates without a zone. Freshness uses
  Australia/Melbourne local dates.

© Milk Value Portal. The [terms of use](https://milkvalue.com.au/terms-of-use/)
state educational and guidance purposes only and disclaim accuracy,
currency and completeness of third-party information. No open licence
or commercial reuse grant identified. See [source notes](references/source-notes.md).

Milk Value’s robots.txt lists no excluded paths for crawlers.
