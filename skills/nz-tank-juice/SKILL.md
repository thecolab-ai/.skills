---
name: nz-tank-juice
description: "Look up TANK Juice New Zealand menu descriptions and listed NZD prices by size for smoothies, juices, salads and wraps. No ordering, local availability, nutrition or allergen checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "TANK New Zealand"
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
  thecolab.source_url: "https://www.tankjuice.co.nz/menu"
  thecolab.allowed_domains: "www.tankjuice.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# TANK Juice NZ menu prices

From this directory, list a section, then pass the full printed name or
slug from that section for one product's prices and menu description.
Names ignore case, accents, quotes and dash styles. Use the exact slug
for ambiguous names. The four sections are `smoothie`,
`juice`, `salad` and `wrap`.

```bash
python3 scripts/cli.py smoothie
python3 scripts/cli.py smoothie --product tank-mango --json
python3 scripts/cli.py juice --product "Tank C"
python3 scripts/cli.py salad --product classic-caesar-salad
python3 scripts/cli.py wrap --json
```

- Cite the TANK product or listing URL, page publication time and UTC
  retrieval time. Quote `price_nzd` with its exact size or food label.
  The optional description uses menu wording and may omit ingredients.
  A size name gives no volume. No orders, store stock, nutrition or
  allergen checks.
- Report any warning in `meta.note`. For salads and wraps the listing
  quick-view data can disagree with the product page. Quote only the
  product page figure and say the actual price is unknown when they
  conflict. Quick-view data does not establish a customer-facing price.
- These are undated menu prices in NZ dollars. Store and checkout
  prices, holiday surcharges and availability are unknown. The site
  publication time in `meta.latest_data` is no guarantee of freshness.
  Flag `possibly_stale` when either page is over 90 days old.
- `section_total` counts all cards including skips. `returned` counts
  products shown. Disclose `partial` and skipped entries. Each section
  is one page. No bulk price downloads.
- A section without product cards fails verification (exit 6). Exit 2 means invalid input or no match in a populated section, 4 blocked or rate limited,
  5 unavailable and 6 changed or unverified data.

[Menu](https://www.tankjuice.co.nz/menu) · [Terms](https://www.tankjuice.co.nz/terms-of-use)
· [Source notes](references/source-notes.md). TANK reserves all rights.
The terms provide no open reuse licence. Do not assume permission for
commercial reuse or redistribution. TANK may correct pricing errors and
availability varies by store.
