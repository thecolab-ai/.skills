---
name: au-chemist-direct
description: "Find Australian Chemist Direct catalogue prices for personal care products such as toiletries, nappies and skincare. Look up AUD prices, barcodes, SKUs and storefront availability by variant. No advice, prescription processing or supply checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Chemist Direct"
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
  thecolab.source_url: "https://www.chemistdirect.com.au/"
  thecolab.allowed_domains: "www.chemistdirect.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Chemist Direct Australia

For personal research on public retail prices only. No medical advice, medicine
selection, prescription handling or determination of supply eligibility.
Never send personal information, health details or prescription codes.

From this folder, use a known product handle directly. For example

```bash
python3 scripts/cli.py product reach-toothbrush-between-medium --json
```

For product discovery, robots.txt disallows automated access to this path. Check that your use is allowed.
The restriction covers [search](https://www.chemistdirect.com.au/robots.txt).

```bash
python3 scripts/cli.py search toothbrush --json
```

- Search returns up to five suggestions with advertised AUD ranges. There is
  no paging, source date or catalogue total. Even a short list is partial.
- Pass the returned handle to `product`. Quote the exact variant, SKU, barcode
  if supplied, AUD price and link. A storefront availability flag gives no
  quantity, delivery guarantee or assurance that the item can be supplied.
- Show both retrieval times (UTC). Product and variant record updates retain
  their source offsets. They do not date changes to price or stock. Freshness
  is unknown. A failed cross-check or an empty search gives no stock evidence.

See [source notes](references/source-notes.md) for field and paging checks.
Omit `--json` for text. `scripts/test_contract.py` runs offline and
`scripts/smoke_test.py` verifies fixtures and one product live.

## Terms

[Chemist Direct terms](https://www.chemistdirect.com.au/pages/terms-and-conditions)
allow ordinary personal, non-commercial browsing and shopping. They prohibit
excessive unauthorised automated extraction. Reproduction or commercial use
requires permission except as allowed by law. Avoid bulk or repeated requests.
The fixture uses the observed structure with synthetic product values.
