---
name: au-pace-athletic
description: "Check Australian Pace Athletic running shoe pickup by size and colour. Search by model, list variants and read branch Click & Collect labels for one variant. No prices, stock counts, delivery promises or reservations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Pace Athletic"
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
  thecolab.source_url: "https://www.paceathletic.com/"
  thecolab.allowed_domains: "www.paceathletic.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Pace Athletic store pickup

Use a model name to find the product handle. Choose the exact colour and
size from `sizes` and pass its variant ID unchanged to `pickup`.

```bash
python3 scripts/cli.py search "nimbus 29"
python3 scripts/cli.py sizes mens-asics-gel-nimbus-29-1011c302-400 --json
python3 scripts/cli.py pickup mens-asics-gel-nimbus-29-1011c302-400 53626312491284 --json
```

All commands support `--json`. Keep the source link and UTC retrieval time.
Search normalises accents, quotes and dashes and gives up to five undated
suggestions. More colours may exist. Keep handles and variant IDs exact.
Sizes returns the options listed in one product feed. Preserve the size
system on each label. Product and variant update times are unknown.

Pickup reports the displayed branch names, addresses and Click & Collect
labels for that variant. Show the selected size and colour with the results.
Quote any branch's `pickup_estimate` as an estimate only. A null means unknown.
Report `meta.skipped_count` and `meta.skipped` for any unreadable suggestions,
variants or stores. Skipped stores have unknown pickup status.
The site supplies no pickup timestamp or guaranteed branch total. An omitted
shop has unknown availability. A negative pickup label says nothing about
delivery. Stock can change before collection. No holds, purchases, prices
or quantity checks.

JSON contains `meta` and `results`. Pickup includes the selected `meta.variant`
and a separate `meta.product_source`. Treat search and branch lists as partial
(`paging_complete=false`). An unknown variant or invalid input exits 2, blocked or
rate limited 4, upstream failure 5, missing or inconsistent pages 6.
Report pickup as unknown on any error, including a missing store panel.

[Pace Athletic terms](https://www.paceathletic.com/policies/terms-of-service)
limit use to personal, non-commercial purposes. Seek permission for other
use. See [source notes](references/source-notes.md) for parsing limits.

The feed’s updated_at follows request time, so product and stock update dates are unknown.

An empty suggestion list succeeds (exit 0). It leaves catalogue coverage unknown.
