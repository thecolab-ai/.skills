---
name: auckland-devonport-chocolates
description: "Search Devonport Chocolates in Auckland, New Zealand for online gift boxes, bars and chocolate options, posted NZD prices and online availability flags. Covers the All Our Chocolates collection only. No shop stock, delivery quotes, dietary advice or ordering."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "shopping"
  thecolab.source_owner: "Devonport Chocolates"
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
  thecolab.source_url: "https://www.devonportchocolates.co.nz/collections/all"
  thecolab.allowed_domains: "www.devonportchocolates.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Devonport Chocolates online prices

Search [All Our Chocolates](https://www.devonportchocolates.co.nz/collections/all)
from this directory. The optional title substring ignores case.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --title "Chocolate Spoons" --json
python3 scripts/cli.py --title "Chocolate Shoe" --json
```

- Report the displayed NZD price and quote each option's own NZD price and
  online availability flag. A null option means the default variant.
  An item can have both available and unavailable options. The site labels
  ordinary prices as sale prices too. No discount or previous price is implied.
- Include collection and product links, product counts, page counts, UTC
  retrieval time. Feed timestamps can reflect retrieval, so `updated_at` and `latest_data` are null.
  Price and availability freshness are unknown. No physical shop stock,
  quantities, dispatch promises or dietary guidance.
- Report partial coverage and skipped product handles or option positions.
  A search miss covers only verified product titles. Other products in the
  store feed outside this collection are excluded.

[Terms of service](https://www.devonportchocolates.co.nz/policies/terms-of-service)
state that posted prices can change without notice and can differ from shop
prices. Shipping, handling, customs and import charges are excluded unless
stated. Separate promotion terms can apply. No general reuse licence was
found. Credit Devonport Chocolates and check permission before reuse.
See [source notes](references/source-notes.md).

A verified empty listing exits 0. Check the source before relying on availability.
