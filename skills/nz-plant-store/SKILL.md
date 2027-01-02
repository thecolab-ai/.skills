---
name: nz-plant-store
description: "Check The Plant Store New Zealand garden categories for live plant listings, card prices and stock labels. Look up individual plants by product path for pot sizes, NZD prices and offer availability. No gardening advice or delivery estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "The Plant Store"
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
  thecolab.source_url: "https://www.theplantstore.co.nz/"
  thecolab.allowed_domains: "www.theplantstore.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Plant Store NZ

Use for a public catalogue lookup. Run from this skill directory using
Python 3.10+ and network access. No key required.

```bash
python3 scripts/cli.py category lavender --name bella
python3 scripts/cli.py category fruit-trees --name "raspberry heritage" --json
python3 scripts/cli.py plant lavender/lavender-pacific-blue
python3 scripts/cli.py plant fruit-trees/raspberry-heritage-pb5 --json
```

1. For a category URL ending in `/products/fruit-trees/`, pass `fruit-trees`.
   Optionally filter by a case-insensitive name fragment. The full card count
   is checked before filtering, including hidden cards. This covers one
   collection. An empty collection exits 6, because it
   cannot be confirmed. An unmatched filter exits 2. A miss
   cannot rule out listings in other collections.
2. A card price can be for a sold-out size, even if the plant is labelled
   in stock. Pass the returned `path` to `plant` for the published structured
   offers. Quote the SKU, option, NZD price and availability together.
   A path can have one or two segments. A null option means the offer
   has no size label. A sold-out card showing $0.00 is not a free offer.
   Offer totals count the structured offers only. The size selector can list
   additional supplier rows. Report partial coverage when `paging_complete`
   is false. No stock quantities, multi-buy discounts or delivery dates.
3. Cite the source URL and UTC retrieval time. The listings have no stated
   update timestamp. Current inventory and fulfilment are unconfirmed.

The [store policies](https://www.theplantstore.co.nz/store-policies/) page
reserves all rights to The Plant Store. No open licence is stated.
[robots.txt](https://www.theplantstore.co.nz/robots.txt) signals search allowed,
reference use and no AI training. For listed crawlers including GPTBot,
robots.txt disallows automated access to this path. Check that your use is allowed.

See `references/source-notes.md` for coverage. `scripts/provenance.py` supplies
the JSON envelope. `scripts/test_contract.py` tests offline and
`scripts/smoke_test.py` checks fixtures and two live pages.
