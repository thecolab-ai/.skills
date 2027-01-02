---
name: nz-my-food-bag
description: "Check New Zealand My Food Bag and Bargain Box weekly meal names for the dated menus on the public page, including Gourmet, Vegan & Veggie and Gluten Free. Personal use only. No account menus, recipes, dietary advice, order availability or checkout."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "My Food Bag Ltd"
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
  thecolab.source_url: "https://www.myfoodbag.co.nz/on-the-menu"
  thecolab.allowed_domains: "www.myfoodbag.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# My Food Bag and Bargain Box weekly menus

Run from the skill folder. No authentication required.

```bash
python3 scripts/cli.py gourmet
python3 scripts/cli.py bargain-box --json
python3 scripts/cli.py my-food-bag --search "15-minute"
```

Choose `my-food-bag`, `veggie`, `gluten-free`, `gourmet` or `bargain-box`.
The default lists each visible menu week for that bag. Filter with
`--week YYYY-MM-DD` using an exact returned date and/or `--search` for
a case-insensitive substring in the meal name. No match in a populated menu is an error.

Each date identifies a menu week in Pacific/Auckland time. The page
gives no update timestamp. Retrieval time is UTC. In JSON, `week_counts`
and `listed` count verified entries across displayed weeks before filtering,
`total` counts matches and `latest_data` is the latest menu date.
Keep the week with each meal. Cooking times appear only when included in
the title. These previews cannot confirm delivery dates, stock, available
choices for an account, allergens or dietary suitability. Undated Ready
Made Meals are outside this lookup.

Use the [menu](https://www.myfoodbag.co.nz/on-the-menu) for personal
use only. Under [section 38 of the terms](https://www.myfoodbag.co.nz/terms),
My Food Bag Ltd reserves rights and allows downloads for personal use.
Other reproduction, changes, transmission or distribution need prior
written consent. No commercial reuse permission is assumed. MIT covers
the code. See [source notes](references/source-notes.md).

When present, `is_default_choice` and `surcharge` describe the preview product
named in `meta.product`. Quote the published surcharge value as shown.
The charging basis is unspecified. Do not infer a per-person price, a total
or an account's default choices. Omitted values are unknown.

Identical weekly menus for the same NZ date count once. Conflicting copies exit 6.
A dated week with an empty recipe array exits 0 when selected. Offerings remain unknown.
An empty week or unreadable meal marks the menu partial. Report affected
weeks and `skipped_count` with the names or positions in `skipped`. A miss
that covers an incomplete week exits 6 because its offerings are uncertain.
