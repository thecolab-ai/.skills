---
name: nz-resource-consent-fees
description: "Look up current fee-year resource consent deposits, planning fees, hourly charges and hearing costs in Whangārei and Horowhenua, New Zealand. Includes land use and subdivision entries. No total estimates or advice on consent requirements."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,manawatu-whanganui"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Whangārei District Council and Horowhenua District Council"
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
  thecolab.source_url: "https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Resource-Management-Admin-Fees"
  thecolab.allowed_domains: "www.wdc.govt.nz,www.horowhenua.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Resource consent fees

Read a New Zealand district council's resource consent and planning charges for the current July–June financial year.

```bash
python3 scripts/cli.py whangarei
python3 scripts/cli.py horowhenua --json
```

- [Whangārei](https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Resource-Management-Admin-Fees) lists resource management applications, public notification, meetings, rejection, extra hours and site searches. Charges are deposits unless otherwise stated. The public notification note assumes a specified advance that can differ from the general application deposit. Preserve that condition. Hearing costs appear in the final notes. The separate professional fee schedule is outside this lookup.
- [Horowhenua](https://www.horowhenua.govt.nz/Services/Building-Planning-Services/Planning/Planning-Fees-Charges) separates deposits, other applications, processing and monitoring, miscellaneous fees and hearings. Keep the non-refundable deposit rule, fast-track wording, processing charges, cap exclusions and final notes with the relevant amounts.

Cite the council, copyright, URL, UTC retrieval time and fee year (`latest_data`, Pacific/Auckland). Amounts are NZD, GST inclusive unless stated. In JSON use `meta.general_notes`, `meta.final_notes`, `warning` and section `notes` alongside the item and fee. `total` counts tables and `fee_rows` counts charge lines including cross-references. Paging covers the one selected page.

Do not calculate a balance or infer consent requirements. The revision date and current cost for any particular application are unknown. Missing or out-of-period schedules give an error. See [source notes](references/source-notes.md).

## Reuse

- [Whangārei copyright](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright) permits personal, informational, non-commercial use. Other copying or republication requires permission.
- [Horowhenua copyright](https://www.horowhenua.govt.nz/General-Pages/Disclaimer-and-Copyright) allows printing individual pages and downloading a single copy for personal, non-commercial use. Reproduce accurately, avoid misleading or derogatory use and acknowledge the source and council copyright.
