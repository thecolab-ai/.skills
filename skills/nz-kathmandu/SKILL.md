---
name: nz-kathmandu
description: "Look up Kathmandu New Zealand outdoor clothing, tents, packs and camping gear. Search product suggestions and check NZD prices and online availability by colour, size and SKU. No store stock or member pricing."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "retail"
  thecolab.source_owner: "Kathmandu Limited"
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
  thecolab.source_url: "https://www.kathmandu.co.nz/"
  thecolab.allowed_domains: "www.kathmandu.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Kathmandu New Zealand

Use for personal research on public NZ storefront prices and online availability.
For local store inventory, member deals and delivery estimates this skill has no data.

Run from the skill folder with Python 3.10+ and network access. No key required.

```bash
python3 scripts/cli.py search tent --json
python3 scripts/cli.py product epiq-mns-hooded-down-jacket-v2-black-black --json
```

1. Search for a product keyword. The predictive endpoint returns up to five suggestions.
   There is no next page, source date or catalogue total. Treat these as partial even
   if fewer than five come back. A missing product may still be sold.
2. Pass the exact returned handle to `product`. Match the variant and SKU before
   quoting the NZD price. The product feed supplies decimal dollars and the Ajax feed
   supplies online availability. They must agree on variant IDs, options and prices.
   Availability is a storefront flag. Quantity and fulfilment are unknown.
3. Cite the variant URL and retrieval time (UTC). `meta.latest_data` and row
   `updated_at` are product and variant record updates with source offsets.
   They don't date price or stock changes. The availability feed has its own retrieval
   timestamp and no stock timestamp. Flag old updates, and treat freshness as unknown.
   Errors, including a failed cross-check or empty suggestions, give no stock evidence.

See `references/source-notes.md` for feeds and truncation checks.

Omit `--json` for text. `scripts/provenance.py` provides the JSON envelope.
`scripts/test_contract.py` checks the CLI offline and `scripts/smoke_test.py` runs
fixture checks and a bounded live lookup. Fixtures mirror the trimmed response
structure using synthetic values to avoid distributing site content.

## Use restrictions

[Kathmandu's website terms](https://help.kathmandu.co.nz/support/solutions/articles/51000164003-website-terms-conditions)
reserve intellectual property rights to Kathmandu and its licensors. They allow local
saving or printing for personal information, research or informing others about the
site. Commercial use, including of product information, requires prior written
permission. Other copying, distribution or publication is restricted. The code
licence does not cover the data.
