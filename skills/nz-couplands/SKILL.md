---
name: nz-couplands
description: "Browse Coupland’s Bakeries New Zealand food ranges, displayed NZD prices by product and pack, and in-store, Click & Collect or Click & Ship labels. No store stock, checkout, delivery cost or weekly flyer."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Coupland’s Bakeries"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.couplands.co.nz/our-foods/"
  thecolab.allowed_domains: "www.couplands.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Coupland’s Bakeries food ranges

From this directory, list the New Zealand bakery's food ranges, then
pass a returned `path` to see subcategories or products. Search filters
names on the selected page only. For bread it checks both the dropdown
label (`name`) and the linked tile heading (`range_name` when present).
“and” matches “&” and “9 pack” matches “9pk”.

```bash
python3 scripts/cli.py
python3 scripts/cli.py bread --search "Daily Fresh"
python3 scripts/cli.py bread/daily-fresh --search "White Toast" --json
python3 scripts/cli.py biscuits/biscuit-packs --search Afghan
python3 scripts/cli.py pastry-goods/our-finest-pies --json
```

- Cite the range or product link and UTC retrieval time. The listings
  give no price date. Treat prices as possibly stale. Keep the pack
  name and NZD price together, including any `from` qualifier.
- `price_nzd` is null for a price the catalogue hides. Say unknown.
  Quote purchasing labels as listed. No stock, delivery, order, local
  store price or weekly flyer checks.
- Each response covers a single range page. `page_total` counts all
  cards, `returned` counts matching verified rows. Report `partial`
  and skipped cards. Unverified empty ranges exit 6. Invalid paths and misses on populated pages exit 2, blocked or
  rate limited 4, unavailable 5, unverified layout or paging 6.

[Our foods](https://www.couplands.co.nz/our-foods/) ·
[Online store conditions](https://www.couplands.co.nz/online-store/) ·
[Source notes](references/source-notes.md).

© Coupland’s Bakeries. All rights reserved. No open reuse licence found.
Do not assume permission for commercial use or republication. The
operator says availability depends on store stock and only some lines
can be shipped or collected.
