---
name: au-7-eleven-offers
description: "Look up Australian 7-Eleven in-store food and drink offer cards, multi-buy labels, member conditions and end dates. Excludes banners, app inventory, store prices and stock."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "7-Eleven Australia Pty Ltd"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.7eleven.com.au/offers.html"
  thecolab.allowed_domains: "www.7eleven.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# 7-Eleven Australia in-store offers

Read the [Current offers in-store cards](https://www.7eleven.com.au/offers.html).
A case-insensitive substring matches the item or price label. Omit it for all cards.
Use `--conditions` to also search the fine print for products in a bundle,
membership or delivery terms. A match can be an exclusion. Check the wording
before reporting what qualifies.

```sh
python3 scripts/cli.py cadbury --json
python3 scripts/cli.py onigiri
python3 scripts/cli.py coffee --json
python3 scripts/cli.py --conditions muffins --json
```

Quote the AUD offer label together with the item and every conditions paragraph.
Preserve pack sizes, quantities, app requirements, exclusions and delivery limits.
Skip banners, New in-store, app listings and store-specific prices. Stock and
redemption at any given store are unknown. If `meta.partial` is set, report
the coverage warning and any `meta.skipped_count` and `meta.skipped` names.
The total includes skipped cards. An intact empty section returns no offers and exit 0.
A filtered miss with skipped cards exits 6.

The source gives a calendar end date (`valid_to`), without an exact time.
`past_end_date_in_sydney` compares with Australia/Sydney for reference only.
Flag past dates and check the store's local date at the boundary. Never infer
availability from this flag. No reliable start or update date is supplied.

[Website terms](https://www.7eleven.com.au/terms-and-conditions.html) restrict
use to users in Australia and personal purposes. Use extracts only, keep copies
unchanged, acknowledge 7-Eleven Australia Pty Ltd and avoid commercial use.
All rights reserved. See [source notes](references/source-notes.md).
