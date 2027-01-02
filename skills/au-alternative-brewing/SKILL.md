---
name: au-alternative-brewing
description: "Search Alternative Brewing Australia for coffee machines, grinders and barista accessories. Check advertised AUD prices and offer flags by option, bundle or SKU on one listing. No stock or dispatch guarantees, freight or purchases."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Alternative Brewing"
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
  thecolab.source_url: "https://alternativebrewing.com.au/"
  thecolab.allowed_domains: "alternativebrewing.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Alternative Brewing Australia

Find [coffee equipment](https://alternativebrewing.com.au/) by name, then
read the Australian dollar offers for a handle or clean product URL.

```bash
python3 scripts/cli.py search "coffee machine"
python3 scripts/cli.py product varia-evo-hybrid-coffee-grinder
python3 scripts/cli.py product kinto-travel-tumbler --find "Stainless Steel" --json
```

Search returns up to ten predictive suggestions with handles, vendor
and product type when published. This is
always partial. No catalogue total is available. A suggestion need not
match every word. Check the exact listing before quoting a price.

Product returns options on one page. Filter with `--find` for a
case-insensitive substring in the option label or SKU. Accents, quote
and dash variants are tolerated. The slash between option parts can
be omitted as in `--find "350ml Black"`. Keep the product
and option together. “Default Title” means the store gave no distinct
option label. A grinder sold alone can share a page with a motor bundle.
Report the listed AUD price, price validity date, SKU, option URL and
exact offer flag. The optional `compare_at_price_aud` is a store comparison
figure. It does not establish a previous selling price or a discount.
An InStock flag can include pre-orders. Physical
inventory, dispatch time, shipping costs and final price are unknown.
No ordering or account actions.

All commands support `--json`. Include the source URL and UTC retrieval
time. Report listed, verified and returned counts, partial coverage,
skipped variants and unmatched offers. Complete means every published
variant on this listing matched one offer. Variant timestamps can reflect page load, so
`updated_at` and `latest_data` are null. Price and availability change times are unknown. Treat the
date-only price validity as inclusive in Australia/Brisbane (assumed).

Zero suggestions succeed and leave product availability unknown.
Exit 2 means invalid input, no matching option or missing product, 4 blocked,
5 upstream unavailable, 6 unverifiable listing. Report failures as unknown.

The [store terms page](https://alternativebrewing.com.au/policies/terms-of-service)
describes privacy and secure shopping. No open licence or commercial reuse
permission identified. Credit Alternative Brewing and check permission
before reuse. See [source notes](references/source-notes.md).
