---
name: nz-warehouse-mobile
description: "Look up New Zealand Warehouse Mobile prepaid Combo and Pack prices including GST, base data, calls, texts, validity, renewal and international calling destinations from the published terms. Excludes promotions, retired combos, roaming and recommendations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Warehouse Mobile"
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
  thecolab.source_url: "https://www.warehousemobile.co.nz/terms/packs-and-combos-terms-and-conditions"
  thecolab.allowed_domains: "www.warehousemobile.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Warehouse Mobile prepay

Read the two active offer tables in the [Pack and Combo terms](https://www.warehousemobile.co.nz/terms/packs-and-combos-terms-and-conditions).
Use the base allocations for NZ use only. No account access or purchases.

```bash
python3 skills/nz-warehouse-mobile/scripts/cli.py
python3 skills/nz-warehouse-mobile/scripts/cli.py --kind combo --json
python3 skills/nz-warehouse-mobile/scripts/cli.py --kind pack --json
```

Prices are NZD including GST. Keep the allocation and `meta.conditions`
together for any age warning, fair use, calling exclusions and rollover. A Combo lasts one
month and renews with sufficient credit. A Pack lasts 28 days without
automatic renewal. Do not infer a data allowance from an offer listing only
calls and texts. Excludes rewards, bonus data, casual rates and retired plans.
Read `meta.calling.pack` for Talk Pack minutes and `meta.calling.combo`
for Combo minutes. Keep the landline, mobile, territorial and number
exclusions with the lists. These apply to standard calls from NZ.
If both calling lists are absent, `meta.calling` is empty and the result
is partial. Give the base offers with the warning in `meta.conditions`.
Destination counts differ between the terms and advertising.

`meta.latest_data` is the NZ date on the terms. Retrieval is UTC. The page
has no pagination. `catalogue_total` counts all active table rows and
`total` counts readable matches. Report `meta.skipped_count` and `meta.skipped` when `meta.partial` is true. See [source notes](references/source-notes.md).

[Warehouse Mobile terms](https://www.warehousemobile.co.nz/terms) and
[fair use policy](https://www.warehousemobile.co.nz/terms/fair) apply.
No open licence or commercial redistribution permission identified. Link to
the source and check permission before reuse. Fixture prices and allowances
are synthetic.
