---
name: au-lifely
description: "Search Lifely Australia furniture by name or SKU and check AUD prices and storefront stock labels per size, colour or bundle, including preorders. No delivery estimates, coupon prices or local inventory."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Lifely"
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
  thecolab.source_url: "https://lifely.com.au/"
  thecolab.allowed_domains: "lifely.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Lifely Australia furniture

For a known listing, pass its product handle directly. Search can suggest
handles from furniture names and SKUs. For search, robots.txt disallows
automated access to this path; check that your use is allowed.

```bash
python3 skills/au-lifely/scripts/cli.py search "sofa bed" --limit 2
python3 skills/au-lifely/scripts/cli.py search CAT-EDT-NAL --json
python3 skills/au-lifely/scripts/cli.py product snuggle-sofa-bed
python3 skills/au-lifely/scripts/cli.py product lifely-caterpillar-extendable-dining-table --json
python3 skills/au-lifely/scripts/cli.py product noah-dining-chair
```

Search returns up to five predictive suggestions by default (limit 1–10).
There is no paging or known total. Treat these as partial, even with one hit.

Product returns all matching storefront variants. Always include the SKU,
option (null for the default), AUD price before codes and stock label.
A low price may refer to a bench alone. Preserve Pre-Order separately
from In Stock. No quantities, delivery promises, local availability or orders.
Gift cards and fabric swatches without stock badges have unknown availability
(`stock_label` null and `complete` false). A swatch price of AUD 0.00 must
match both the public selector and product feed. Delivery costs are unknown.

Both commands support `--json`. Meta includes source URL, UTC retrieval time,
returned count, total and completeness. Product latest_data is null because updated_at can reflect retrieval. The price and stock change dates are unknown.
Search has no source date. A verified empty suggestion list exits 0.
Exit 2 covers invalid input and unknown handles, 4 blocked or limited,
5 network failure or redirection to the New Zealand store, and 6 changed data.

[Lifely terms](https://lifely.com.au/pages/terms-of-service) prohibit
unauthorised scraping or collection of personal information, interference
with the service and infringement of rights. All rights reserved. Use only
public product facts. See [source notes](references/source-notes.md).
