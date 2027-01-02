---
name: sydney-pearl-seafoods
description: "Check Sydney, Australia seafood prices by pack size for prawns, oysters, salmon and other products at Pearl Seafoods. Returns AUD online prices and the storefront availability flag. No stock quantities, delivery slots or wholesale pricing."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "sydney"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Pearl Seafoods Pty Ltd"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://pearlseafoods.au/products.json"
  thecolab.allowed_domains: "pearlseafoods.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sydney Pearl Seafoods

From this directory, pass part of a product title, ignoring case. Use
singular terms to match singular and plural spellings where possible.

```bash
python3 scripts/cli.py "tiger prawn" --json
python3 scripts/cli.py "fresh sydney rock"
```

- Quote the full pack label with each AUD price and variant link. The
  amount applies to that option, which might be a box or multiple dozen.
  Keep unavailable variants distinct. The listing flag comes from the
  online feed. Physical stock, pickup and delivery are unknown even if true.
- Give the source and UTC retrieval time. The variant timestamp tracks retrieval,
  so `variant_updated_at` is null. Price dates and freshness are unknown.
- Totals cover one public retail feed. It can omit products shown elsewhere.
  Results count matching variants. An unmatched search exits 2. An empty feed, a full page at
  the feed limit or malformed data exits 6. The feed has no count, so an empty one proves nothing.

© Pearl Seafoods Pty Ltd. All rights reserved. The
[terms of service](https://pearlseafoods.au/policies/terms-of-service)
warn that information may be inaccurate or outdated and prices may change
without notice. Some clauses, including prohibited uses, appear abbreviated.
No open licence found. Check permission before reuse, particularly for
commercial use. See [source notes](references/source-notes.md).
