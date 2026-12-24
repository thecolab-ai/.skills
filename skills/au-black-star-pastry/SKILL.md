---
name: au-black-star-pastry
description: "Check Black Star Pastry Australia’s online cake and pastry prices by product, portion size, dimensions or box label. Lists published AUD prices and availability flags. Excludes store stock, checkout and pickup dates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "food"
  thecolab.source_owner: "Black Star Pastry"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://blackstarpastry.com/collections/cakes"
  thecolab.allowed_domains: "blackstarpastry.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Black Star Pastry Australia

Read an online collection from this directory. Choose `cakes`, `pastries`,
`tier-cakes`, `celebration-cakes` or `catering-boxes`. Use `--search` for a
case-insensitive substring in the product name or option label.

```sh
python3 scripts/cli.py cakes --search watermelon
python3 scripts/cli.py pastries --search "Pie Box" --json
python3 scripts/cli.py tier-cakes --search large
```

- Quote the full product, option field and label with its AUD price, online
  availability flag and variant link. Keep portion counts and dimensions as
  printed. “Default Title” has no additional option information. The shop
  includes other products such as gift cards in some collections.
- These flags cannot establish order capacity, a delivery date, pickup
  eligibility or store stock. The site's service notices can limit orders
  even for available items. No checkout or store lookup.
- Report `returned` out of `verified_variants`, `total_products`, collection
  URL and UTC retrieval time. If `partial`, give `skipped_count` and the
  affected product or option identifiers and positions in `skipped`.
  Treat `updated_at` as a feed timestamp that can refresh on access.
  Product and price dates are unknown and `latest_data` is null.

[Black Star Pastry terms](https://blackstarpastry.com/policies/terms-of-service)
state AUD prices include applicable taxes unless specified otherwise.
Site content requires prior written consent for use, reproduction or
distribution. No open licence identified. Check permission for your use.
See [source notes](references/source-notes.md). JSON uses
`scripts/provenance.py`. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` live.
