---
name: nz-coffee-club
description: "Look up The Coffee Club New Zealand desktop café menu by item, description or section, including listed breakfast and lunch prices in NZD. Kids and drinks usually have names only. No local stock, allergy checks or orders."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "The Coffee Club New Zealand"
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
  thecolab.source_url: "https://thecoffeeclub.co.nz/menu/"
  thecolab.allowed_domains: "thecoffeeclub.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# The Coffee Club NZ café menu

Run from this directory. Choose one desktop menu section and optionally
search for a name fragment in that section.

```bash
python3 scripts/cli.py all-day-breakfast --search "eggs bene"
python3 scripts/cli.py classics --search "fish and chips" --json
python3 scripts/cli.py fresh-salads --search edamame --include-description --json
python3 scripts/cli.py hot-beverages --search "flat white" --json
```

Sections are `all-day-breakfast`, `classics`, `burgers`, `sandwiches`,
`tacos-nachos`, `fresh-salads`, `kids-meal`, `hot-beverages` and
`cold-beverages`. Kids and drinks pages currently give names only.

- Search matches names by default. Use `--include-description` to also
  search the menu’s own `description` when present. “and” matches “&”.
  These descriptions may omit ingredients. Avoid dietary or allergy claims.
- Quote the desktop item name and listed amount. Say price unknown
  when `price_nzd` is null. NZD is inferred from the New Zealand menu.
  Mobile names and items can differ. This does not cover local café
  availability or pricing, promotions, complete ingredients or orders.
- Cite the section URL, page modification timestamp with offset
  (`meta.latest_data`) and UTC retrieval time. The page gives no price
  effective date. Flag possible staleness when `possibly_stale` is true
  (over 90 days since the last page edit).
- Each section is one page. `section_total` counts desktop entries before
  filtering and includes skips. `returned` counts verified matches.
  If `partial`, mention the skipped items. Exit 2 means invalid input
  or no match, 4 blocked, 5 unavailable and 6 unverified data.

[Menu](https://thecoffeeclub.co.nz/menu/) · [Privacy policy](https://thecoffeeclub.co.nz/privacypolicy/)
· [Source notes](references/source-notes.md).

© The Coffee Club New Zealand. The footer reserves all rights. No public
menu reuse licence found. Do not assume permission for redistribution
or commercial reuse.
