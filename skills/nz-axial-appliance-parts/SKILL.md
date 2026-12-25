---
name: nz-axial-appliance-parts
description: "Look up replacement appliance parts by exact Axial SKU or search New Zealand listings for dishwasher, oven, fridge and vacuum spares. For personal viewing of NZD prices and online availability flags. No compatibility decisions, stock counts or ordering."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "Axial Appliance Servicing Ltd"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://axial.co.nz/shop/"
  thecolab.allowed_domains: "axial.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Axial NZ appliance parts

Read the [Axial shop](https://axial.co.nz/shop/) for personal use.
Run from this directory.

```sh
python3 scripts/cli.py search dishdrawer
python3 scripts/cli.py search dishdrawer --page 2 --json
python3 scripts/cli.py sku 524922P --json
python3 scripts/cli.py sku 8582194113022
```

- Search uses store matching. Use one term of up to 100 characters.
  Follow `next_page` until null. Pages 1–1000 hold up to five results
  in catalogue order. Total is unknown until the last page, where it
  reflects offset plus rows. Later pages exclude earlier matches.
  Listings may change between calls.
- Use `sku` for one exact code, checked without regard to case. Some
  products have a number in the title but no SKU. Search the title
  instead if needed. Keep the product name and link together. Never
  infer fit, handedness or a part code from the URL.
- Cite undated NZD prices, retrieval time in UTC and source URL.
  Availability reflects online flags only. Report backorders and
  non-purchasable flags. Products with options show parent data only.
  No physical stock, dispatch times, repair guidance or orders.
- An empty list is checked with a second request for the store's own total.
  A total of zero exits 0 with no results and leaves stock unknown. Without
  that total it exits 6. Invalid input or an out-of-range page exits 2, blocked
  access 4, network failure 5 and unverifiable prices, SKU mismatch or invalid
  format 6.

## Terms

[Axial terms](https://axial.co.nz/terms-conditions/) permit personal
viewing only. Content remains Axial's property. Do not modify site
content or interfere with the website. Prices include GST unless stated
otherwise and may change without notice. MIT covers the code.
See [source notes](references/source-notes.md).
