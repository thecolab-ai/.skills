---
name: au-kathmandu
description: "Search Kathmandu Australia for outdoor clothing and camping gear, then check AUD prices and advertised availability by size, colour and SKU. Excludes store stock, member deals and delivery estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Kathmandu Pty Limited"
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
  thecolab.source_url: "https://www.kathmandu.com.au/"
  thecolab.allowed_domains: "www.kathmandu.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Kathmandu Australia

Use the Australian storefront for personal research. From this folder run

```bash
python3 scripts/cli.py search epiq --json
python3 scripts/cli.py product epiq-mns-down-jacket-v3-midnight-navy --json
```

1. Search for a product keyword. Up to five predictive matches are returned.
   These are partial even if fewer than five are shown. No total, paging or source
   date is provided. An empty response cannot establish that an item is unavailable.
2. Use the exact handle for the relevant colour. The product lookup checks AUD
   prices and variant identities across two endpoints before reporting the
   offer label for each size. A mismatch fails the lookup.
3. Quote the SKU, variant link, AUD price and retrieval times in UTC. The published
   offer label gives no quantity or local inventory. Preserve labels like
   `InStoreOnly` verbatim. Search provides no stock evidence. Stock freshness is
   unknown. Report any old record dates. Product and variant timestamps retain
   their published offsets and do not indicate when prices or stock changed.

Omit `--json` for text. See [source notes](references/source-notes.md) for the
fields and limits. `scripts/test_contract.py` checks errors offline.
`scripts/smoke_test.py` exercises fixtures and a live search and product lookup.

## Reuse

[Kathmandu Australia website terms](https://help.kathmandu.com.au/support/solutions/articles/51000164481-website-terms-conditions)
reserve rights to Kathmandu and its licensors. Saving or printing is limited
to personal information, research or informing others about the site.
Commercial use of product information requires prior written permission.
Copying, publication and redistribution are restricted. The fixture uses
substitute product identities and sample values in the observed field structure.
