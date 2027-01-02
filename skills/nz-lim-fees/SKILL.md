---
name: nz-lim-fees
description: "Check New Zealand Land Information Memorandum (LIM) report fees by property type and extra charges for Upper Hutt, Whangārei or Horowhenua. No other councils, quotes, applications or property files."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,manawatu-whanganui,wellington"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Upper Hutt City Council, Whangārei District Council and Horowhenua District Council"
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
  thecolab.source_url: "https://www.upperhutt.govt.nz/council/fees-and-charges/LIM"
  thecolab.allowed_domains: "www.upperhutt.govt.nz,www.wdc.govt.nz,www.horowhenua.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# LIM report fees

Look up one council's published Land Information Memorandum charges for personal, non-commercial use.

```bash
python3 scripts/cli.py upper-hutt
python3 scripts/cli.py whangarei --json
python3 scripts/cli.py horowhenua --json
```

Choose the council explicitly. Quoted `"Upper Hutt"` and `Whangārei` also work.
Give the property category, amount in NZ dollars, and **conditions** together.
These are fee table entries. The final bill is unknown. Do not calculate totals.

- Upper Hutt lists minimum charges. Include excess processing and printing terms and the cancellation refund condition.
- Whangārei lists instalments. Extra processing can cost more. The paper and cancellation fees are separate.
- Horowhenua distinguishes urban residential from rural residential. Keep timing qualifiers and the card charge. The fee table does not specify GST.

JSON `results` contains one row per NZD amount. `meta.total` counts those rows.
Keep `meta.conditions`, including percentage charges or refunds. Cite the council,
`source_url`, `latest_data` (effective date or financial year in Pacific/Auckland)
and UTC `retrieved_at`. Only the current July–June schedule is accepted. No individual update time is given and councils can revise charges.
See [source notes](references/source-notes.md).

## Reuse

- [Upper Hutt terms](https://www.upperhutt.govt.nz/site-footer/Sub-Footer-Links/Terms-and-conditions/Terms-and-conditions) permit personal, informational, non-commercial use of council content only. Third-party material is excluded.
- [Whangārei copyright](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright) permits personal, informational, non-commercial use. Other copying or republication requires permission.
- [Horowhenua copyright](https://www.horowhenua.govt.nz/General-Pages/Disclaimer-and-Copyright) allows printing individual pages and downloading a single copy for personal, non-commercial use. Reproduce accurately, avoid misleading or derogatory use and acknowledge the source and council copyright.
