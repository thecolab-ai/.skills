---
name: nz-building-consent-fees
description: "Read New Zealand building consent and inspection fee schedules for Whangārei and Horowhenua District Councils. Includes fixed initial fees, instalments, PA and PIM columns, levies, amendments and extra charges. No project estimates, legal advice or fee calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,manawatu-whanganui"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Whangārei and Horowhenua District Councils"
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
  thecolab.source_url: "https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Building-Control-Fees"
  thecolab.allowed_domains: "www.wdc.govt.nz,www.horowhenua.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ building consent fees

Read a single council's public building fee tables. Run from this directory.

```bash
python3 scripts/cli.py whangarei
python3 scripts/cli.py horowhenua --json
```

- [Whangārei](https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Building-Control-Fees) publishes
  separate residential and commercial tables. Quote both PA and PIM columns
  with the estimated inspections where shown. Amounts may be instalments.
  Certificate of Acceptance charges have their own tables and additional
  fee notes. Keep the inspection type rule, portal charges and levies.
- [Horowhenua](https://www.horowhenua.govt.nz/Services/Building-Planning-Services/Building/Building-Consents-Information/Building-Consents/Building-Fees-Charges)
  separates initial fixed fees, time-based charges and other fees. Keep the
  lodgement, reconciliation and submission notes with the prices. The initial
  fee notes mention both included and additional submission charges. The
  processing system fee cap has unusual digit grouping at verification.
  Retain the source text and report uncertainties without interpreting a cap
  or resolving which extras apply.

JSON includes all tables on the selected page, in order. Read `meta.general_notes`,
section `conditions`, headings, `rows` and `notes` together. `meta.total` counts
tables. `fee_rows` counts priced or cross-referenced items, excluding headings.
Cite the council, copyright, URL, July–June fee year in Pacific/Auckland
(`latest_data`), and UTC retrieval time. Amounts are NZD, GST inclusive unless
stated. Exact revision time and current individual costs are unknown.
No project calculations or decisions on consent requirements. Changed
or out-of-year tables fail closed. See [source notes](references/source-notes.md).

## Reuse

- [Whangārei copyright](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright) permits personal, informational, non-commercial use. Other copying or republication requires permission.
- [Horowhenua copyright](https://www.horowhenua.govt.nz/General-Pages/Disclaimer-and-Copyright) allows printing individual pages and downloading a single copy for personal, non-commercial use. Reproduce accurately, avoid misleading or derogatory use and acknowledge the source and council copyright.
