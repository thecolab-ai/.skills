---
name: nz-urban-sales
description: "Check Urban Sales New Zealand furniture prices, product and package dimensions, stock labels and dispatch messages for sofas, beds, desks and other furniture. No delivery estimates to an address, shipping costs or fit calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Urban Sales"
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
  thecolab.source_url: "https://www.urbansales.co.nz/"
  thecolab.allowed_domains: "www.urbansales.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Urban Sales furniture in New Zealand

Run from the skill folder using Python 3.10+ and network access. No key required.

```bash
python3 scripts/cli.py search sofa --json
python3 scripts/cli.py product linspire-veva-chenille-4-seater-sofa-off-white
python3 scripts/cli.py product solidwood-seattle-3-seater-sofa-201x80cm-beige-natural-wood --json
```

- Search for a keyword or model. ASCII spellings such as `3-seater` keep
  their punctuation. Queries with non-ASCII characters fold accents, quotes
  and dashes. Use `search TERM --literal` to preserve the original spelling
  when punctuation or accents affect the suggestions.
  The NZ storefront returns price ranges in NZD
  for up to five suggestions. No paging, source date or catalogue total is
  available. Missing suggestions give no evidence of availability.
- Pass the exact handle to `product` for one single-option SKU. Multiple options
  are rejected because the page specifications might describe another variant.
  Keep product and package sizes separate. Preserve the printed units and the
  quantity per box type. Keep each measurement with its `category` when
  supplied, especially for sets. Missing panels and messages are unknown.
  Use the key details, product materials and warranty panels for printed
  specifications such as mattress sizes, frame materials and warranty periods.
  Report the count and names of skipped suggestions or specifications on partial results.
- Quote the NZD price and source stock and dispatch messages with the product URL
  and UTC retrieval time. Dispatch wording is not an arrival guarantee.
  The feed timestamp tracks the request. Product update time is unknown (`latest_data` is null). No stock timestamp or update cadence is given.

Use `--json` for the envelope in `scripts/provenance.py`. See
`references/source-notes.md` for limits. `scripts/test_contract.py` runs offline
checks. `scripts/smoke_test.py` checks fixtures and live data.

[Urban Sales terms](https://www.urbansales.co.nz/pages/terms-conditions)
reserve site content to Urban Sales or its contributors. Written permission is
required for copying, reproduction or distribution. No open licence is stated.
The fixtures use synthetic values in trimmed source structures.

A verified empty lookup exits 0. The source and retrieval time remain available even when no records are listed.
