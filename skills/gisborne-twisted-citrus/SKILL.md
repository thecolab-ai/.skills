---
name: gisborne-twisted-citrus
description: "Find NZ fruit varieties and season labels from Gisborne retailer Twisted Citrus. Look up listed NZD pack prices and pre-order notices for varieties marked Available Now. Excludes delivery charges, subscriptions, checkout and stock guarantees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "gisborne"
  thecolab.place: "gisborne"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Twisted Citrus"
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
  thecolab.source_url: "https://twistedcitrus.co.nz/whats-in-season"
  thecolab.allowed_domains: "twistedcitrus.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gisborne Twisted Citrus

Read [Twisted Citrus’s seasonal guide](https://twistedcitrus.co.nz/whats-in-season) and optionally one linked product page. Run from the skill folder.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --name "finger lime"
python3 scripts/cli.py --available
python3 scripts/cli.py --prices avocados-hass --json
```

- The default lists all cards. `--name` matches part of a name, ignoring case, accents, quotes and dashes. Whole words can be in either order, e.g. `Hass avocados`. Preserve the season wording, including qualifiers such as “Main Crop”. These are the retailer’s labels. They have no year or update date.
- `--available` means the retailer labels the card “Available Now”. **This can include pre-orders.** Use a current card’s exact slug with `--prices`. A guide without cards exits 6. Unknown names, unavailable slugs and filter misses on a populated guide give exit 2. Seasonal examples can change.
- Report any `meta.skipped_count` and `meta.skipped` details for partial guides or packs. A filter miss with skipped cards exits 6.
- Report pack size, one-off price in NZD including GST, product link and any pre-order notice together. Excludes delivery, subscriptions and checkout. Keep dispatch dates as printed in NZ local time (Pacific/Auckland). Leave omitted years unknown.
- The structured offer can say InStock even during a pre-order. Treat it as metadata. Its validity date applies to the default offer. Neither field confirms fulfilment. `retrieved_at` and `product_retrieved_at` record separate UTC fetches.

## Source and reuse

[Terms of Use](https://twistedcitrus.co.nz/terms) state that prices include GST and address unavailable fruit and subscription price changes. [Twisted Citrus](https://twistedcitrus.co.nz/) reserves all rights. No open licence is stated. The skill never follows a reminder or starts an order.

See [source notes](references/source-notes.md). `scripts/provenance.py` supplies JSON metadata. `scripts/test_contract.py` runs offline and `scripts/smoke_test.py` checks the live guide.
