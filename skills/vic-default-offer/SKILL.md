---
name: vic-default-offer
description: "Fetch Victorian Default Offer (VDO) electricity tariffs for Victoria, Australia by distribution network. Use for household or small business daily supply, flat usage, peak, off-peak, solar soak and controlled load rates including GST. No market offers or bill estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Essential Services Commission Victoria"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.esc.vic.gov.au/electricity-and-gas/prices-tariffs-and-benchmarks/victorian-default-offer"
  thecolab.allowed_domains: "www.esc.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victorian Default Offer tariffs

Use the Python 3 standard-library CLI for the Essential Services Commission's
[Victorian Default Offer](https://www.esc.vic.gov.au/electricity-and-gas/prices-tariffs-and-benchmarks/victorian-default-offer).

```bash
python3 skills/vic-default-offer/scripts/cli.py --zone jemena
python3 skills/vic-default-offer/scripts/cli.py --zone ausnet --customer domestic --json
```

- Choose `ausnet`, `citipower`, `jemena`, `powercor` or `united`. Omit
  `--zone` for all five. Choose `--customer domestic` for households or
  `--customer small-business` for consumption below 40 MWh per year.
  By default both groups are returned.
- Quote the effective dates, network, customer class and tariff. Keep each
  supply charge (AUD/day) with its own usage rates (AUD/kWh), including
  GST. Decimal strings preserve source precision.
- Repeat the block thresholds or the complete time windows. Times follow
  Melbourne local time including daylight saving. A controlled load rate
  requires an available controlled load or dedicated circuit.
- No estimated bill or market offer comparison. See
  [source notes](references/source-notes.md) for checks and limitations.

The [commission's page](https://www.esc.vic.gov.au/electricity-and-gas/prices-tariffs-and-benchmarks/victorian-default-offer)
states © Essential Services Commission, all rights reserved. Credit the
commission and check permission before reuse. No source prices are bundled.
