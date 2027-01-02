---
name: au-ferguson-plarre
description: "Look up Ferguson Plarre bakery prices in Victoria, Australia for cakes to share, cupcakes and lunch, small or family savouries. Returns listed AUD prices, specials, minimum quantities, servings and unavailable labels. Excludes local stock and ordering."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Ferguson Plarre Bakehouses"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.fergusonplarre.com.au/cakes-to-share"
  thecolab.allowed_domains: "www.fergusonplarre.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Ferguson Plarre online bakery prices

Use Python 3.10+ and network access from this directory.
Choose one category from `cakes` (Cakes to
Share), `cupcakes`, `lunch`, `small` or `family` (the last three are
savouries). Omit `--find` to list that category. It matches part of a
name, ignoring case.

    python3 scripts/cli.py cakes --json
    python3 scripts/cli.py cupcakes --find photo
    python3 scripts/cli.py small --find "party pie" --json
    python3 scripts/cli.py lunch --find "pack of five"
    python3 scripts/cli.py family --json

- Cite the category URL, UTC retrieval time, matched and total counts.
  These undated pages cover selected categories only. Report partial
  results and skipped names. Treat an unmatched search as inconclusive
  outside that category.
- Keep the product link, pack name, minimum, servings, labels and any
  “from” qualifier with each AUD price. A crossed-out amount is shown
  separately. A zero display gives an unknown price. Missing serving
  counts or minimums are unknown.
- Preserve “Currently unavailable” and “In store only”. Missing labels
  give no assurance of stock. Prices can differ by store and channel.
  No delivery charges, branch checks, order totals or purchases.

[Ferguson Plarre terms](https://www.fergusonplarre.com.au/terms_and_conditions)
limit site material to personal, non-commercial use and require express
consent to copy, reproduce or modify it. MIT covers the code.
See [source notes](references/source-notes.md) for parsing and errors.
