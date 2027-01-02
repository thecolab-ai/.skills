---
name: nz-pool-inspection-fees
description: "Look up New Zealand residential pool barrier inspection, audit and follow-up fees for Whangārei, Tasman or Kāpiti Coast. Excludes pool entry, building consent applications and compliance advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,wellington,tasman"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Whangārei, Tasman and Kāpiti Coast district councils"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Swimming-Pool-Spa-Barrier-Inspections-Fees"
  thecolab.allowed_domains: "www.wdc.govt.nz,www.tasman.govt.nz,www.kapiticoast.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Residential pool inspection fees

Read one council's published inspection fees. Run from this directory.

```bash
python3 scripts/cli.py whangarei
python3 scripts/cli.py tasman --json
python3 scripts/cli.py kapiti --json
```

Whangārei and Kāpiti Coast also work with macrons. Quote both `charge` and
`fee_nzd` with `meta.conditions`. Either column can specify the time unit.

- Whangārei lists a first inspection and recovers actual costs on follow-ups.
  Includes spa pool barriers. Excludes empty pool administration and certificates.
- Tasman describes hourly inspections. The audit fee includes an extra time
  condition with no time allowance or specific extra rate in that row. Keep
  re-inspection, cancellation and IQPI (independent inspector) lodgement separate.
- Kāpiti lists hourly compliance and administration fees and a fixed charge
  for short notice. GST treatment is unknown on this page.

Cite the council, copyright, URL, NZD, `latest_data` (July–June fee year
or start date in Pacific/Auckland), `page_updated` if known and UTC
retrieval time. `total` counts the covered charges in the single schedule.
No bill calculation, building applications, compliance advice, pool admission
or other councils. See [source notes](references/source-notes.md).

## Reuse

- [Tasman terms](https://www.tasman.govt.nz/my-council/about-us/terms-and-conditions/website-terms-of-use)
  allow personal and non-commercial use unless otherwise stated. Credit Tasman
  District Council and acknowledge copyright. Reproduce accurately and avoid
  harmful, derogatory or misleading use. Third-party rights apply separately.
- [Whangārei copyright](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright)
  allows personal, informational, non-commercial use. Other copying or
  republication requires prior written permission.
- [Kāpiti](https://www.kapiticoast.govt.nz/legal-notices/copyright-and-conditions-of-use/)
  reserves copyright. Use as permitted by the Copyright Act 1994. Substantial
  republication requires prior written permission.
