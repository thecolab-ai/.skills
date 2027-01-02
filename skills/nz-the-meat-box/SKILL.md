---
name: nz-the-meat-box
description: "Check New Zealand online butcher The Meat Box for NZD prices and listed availability of beef, chicken, lamb, pork, seafood, small goods, meat boxes and specials. Look up a product's displayed pack size. Excludes delivery, subscriptions and checkout."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "The Meat Box Ltd"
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
  thecolab.source_url: "https://www.themeatbox.co.nz/collections/all-meat"
  thecolab.allowed_domains: "www.themeatbox.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Meat Box NZ

Use Python 3 from this folder. No authentication is required.

```bash
python3 scripts/cli.py list beef --search mince --json
python3 scripts/cli.py list meat-specials
python3 scripts/cli.py product meat-boxes butchers-box --json
```

Choose one collection per call. Supported names are `beef`, `chicken`, `lamb`,
`pork`, `seafood`, `small-goods`, `meat-specials` and `meat-boxes`.
Use `list` with an optional case-insensitive name substring. Then use
`product` with the same collection and an exact handle to check the storefront
and get the displayed pack label. A null label means unknown. Never infer
quantity from a URL, shipping weight or handle. Both commands take `--json`.

Report the NZD price per listing, GST included. Keep any stale-data warning.
Availability is the online listing flag, with no stock count, delivery promise,
subscription discount, freight or checkout confirmation. Specials collection
membership alone does not establish a discount.

`updated_at` is the store's variant update timestamp with UTC offset, which
may change without a price change. Retrieval is UTC. `collection_count` is
the page's unfiltered count, `excluded` counts products marked hidden, and
`total` counts returned matches. No match or incomplete data gives an error.
See [source notes](references/source-notes.md) for checks and limits.

The [terms of service](https://www.themeatbox.co.nz/policies/terms-of-service)
state that prices may change without notice, are in NZ dollars and include GST.
The [terms and conditions](https://www.themeatbox.co.nz/pages/terms-and-conditions)
describe delivery restrictions. Neither grants an open data licence.
