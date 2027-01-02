---
name: au-poolwerx-cleaners
description: "Look up robotic and cordless pool cleaner specifications by SKU or model at Poolwerx Australia. Find cleaning coverage, pool sizes, cycle times, filter types, cables and warranty labels where listed. No stock, pricing, suitability or repairs."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Poolwerx Australia"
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
  thecolab.source_url: "https://www.poolwerx.com.au/shop/robotic-pool-cleaners/"
  thecolab.allowed_domains: "www.poolwerx.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Au Poolwerx Cleaners

List [robotic](https://www.poolwerx.com.au/shop/robotic-pool-cleaners/) or
[cordless](https://www.poolwerx.com.au/shop/cordless-robotic-cleaners/) cleaners.
Supply a listed SKU or exact model name, optionally prefixed by the brand.
An exact case-insensitive SKU takes priority over a normalised SKU or model.
Names must be unique in a complete category.
Matching ignores case, accents and quotes and treats dashes as spaces.

```bash
python3 skills/au-poolwerx-cleaners/scripts/cli.py robotic
python3 skills/au-poolwerx-cleaners/scripts/cli.py robotic 99996211-AWI --json
python3 skills/au-poolwerx-cleaners/scripts/cli.py cordless es-nano
python3 skills/au-poolwerx-cleaners/scripts/cli.py robotic "Duo-X DX4050 iQ"
```

- Cite the source URL and UTC retrieval time. No specification date or
  refresh schedule was found. Report brand, product name and SKU.
- Use the published specification labels, units and qualifiers. These vary
  by model. A cable length is separate from the pool size. Keep warranty
  limits and optional accessories explicit. Missing features are unknown.
  Keep `key_features` separate from `specifications`. Where the seller's
  two sections conflict, quote both with their labels. Empty features mean
  no recognised list. No pricing, local availability, suitability or warranty decisions.
- The first category page supplies total, omitted, skipped, skipped_count and paging_finished.
  Returned counts the results after SKU selection. Report partial coverage
  when complete is false and preserve any missing_fields.
- A verified empty category succeeds. Availability and specifications remain unknown.
- Invalid input or no matching SKU in a populated complete listing exits 2. A missing
  match in an incomplete listing is unknown and exits 6. Blocks exit 4, network
  failures 5 and changed or unverified listings 6. Respect retry_after.

© Poolwerx Corporation Pty. Ltd. [Terms of trade](https://www.poolwerx.com.au/terms-of-trade/)
cover orders and services. No open licence identified. See [source notes](references/source-notes.md).
