---
name: nz-bear-and-moo
description: "Check Bear & Moo New Zealand cloth nappy prices in NZD and online availability by print, size or SKU. Covers nappies, inserts and value packs. No shop inventory or delivery quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Bear and Moo Limited"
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
  thecolab.source_url: "https://bearandmoo.co.nz/collections/cloth-nappies"
  thecolab.allowed_domains: "bearandmoo.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bear & Moo reusable nappies

Check one [NZ collection](https://bearandmoo.co.nz/collections/cloth-nappies?country=NZ)
at a time. Choose `nappies` for the broad cloth nappy range, or use `newborn`,
`swim`, `packs` or `inserts`. Collections overlap.

```bash
python3 scripts/cli.py nappies --query "Tranquil Turtles Cloth"
python3 scripts/cli.py inserts --json
python3 scripts/cli.py packs --query "Newborn" --json
```

All query words must occur in the title, option label or SKU. For a specific
lining keep the SKU suffix together, e.g. `CH786–B`. Omit the query
for a whole collection. An empty feed with matching zero vendor counts exits 0. Missing counts exit 6. A no-match error says nothing about stock.

- Quote the NZD price per listed item or bundle. Include the title, lining
  or other option, SKU if present, online flag and product link. Null option
  denotes the default listing. Null price means unknown.
- Use `price_nzd` for the current listing. The optional `compare_at_price_nzd`
  is the store's comparison figure. It cannot establish a previous selling price.
- A bundle flag does not confirm availability of each selectable print.
  Shop stock, shipping and checkout discounts are unknown.
- Give the UTC retrieval time. Product update times are unknown.
  Feed timestamps follow page retrieval. If `meta.partial` is true, report the
  skipped entries and limit claims to verified options.

Bear and Moo Limited's [terms](https://bearandmoo.co.nz/policies/terms-of-service)
state prices are in New Zealand dollars and allow changes without notice.
The shop may contact buyers about pricing or stock errors. No open licence
identified. See [source notes](references/source-notes.md).

The store's robots.txt restricts sorted, combined and multiply filtered collection URLs.
