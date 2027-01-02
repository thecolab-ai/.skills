---
name: nz-chook-manor
description: "Find New Zealand poultry supply prices at Chook Manor. Check chicken feed, feeders, drinkers, bedding, nesting and coop door options with pack labels and online availability flags. No in-store quantities or freight quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Chook Manor Ltd"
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
  thecolab.source_url: "https://chookmanor.co.nz"
  thecolab.allowed_domains: "chookmanor.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Chook Manor poultry supplies

Look up one retail collection at [Chook Manor](https://chookmanor.co.nz). Choose
`feed`, `feeders-drinkers`, `bedding`, `nesting` or `doors`. The shop includes
some other animal feeds in its food collection.

```bash
python3 scripts/cli.py feeders-drinkers --query "stainless steel poultry drinker"
python3 scripts/cli.py feed --query "emu" --json
python3 scripts/cli.py feeders-drinkers --query OL-DA-18-P05 --json
```

Omit the query to list a whole collection. Match words across title,
option and SKU. Sizes such as `15 kg` and `15kg` match the option first
when the title names several packs. A copied title listing several
sizes can return each of those options. If there are no direct matches,
alphabetic words can also match description text. Flag these results
when `meta.description_match` is true, as descriptions can mention other
products. An unknown name returns a no-match error.

- Quote the NZD price per option with the exact title, size and link. A null
  price is unknown. A higher `compare_at_price_nzd` is a store comparison
  figure only. It does not establish a previous selling price. A null option means the shop uses the default title.
- Keep preorder and discontinued pack wording. Even a preorder-only item
  can have a true online flag. Physical stock, shipping and final charges
  are unknown. Descriptions and delivery restrictions are not returned.
- Include the UTC retrieval time. Product update dates are unknown. Report skipped records when `meta.partial` is true.
  The result then covers only the verified options.

© Chook Manor Ltd. The [terms and conditions](https://chookmanor.co.nz/pages/terms-conditions)
govern orders and supply. No open licence identified. See [source notes](references/source-notes.md).

The store’s robots.txt restricts collection URLs with sorting, combined filters or plus signs, which this lookup avoids.

A zero collection count and matching empty feed exit 0. Stock remains unknown. Missing pages or conflicting counts exit 6.
