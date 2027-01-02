---
name: tas-electricity-tariffs
description: "Look up Tasmania, Australia standing offer electricity prices for common residential and business tariffs and the regulated solar feed-in rate. Includes GST labels, time bands and legacy restrictions. Non-commercial use only. No bill or eligibility calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Office of the Tasmanian Economic Regulator"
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
  thecolab.source_url: "https://www.economicregulator.tas.gov.au/for-customers/current-regulated-prices"
  thecolab.allowed_domains: "www.economicregulator.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tasmanian regulated electricity prices

For non-commercial use only. Use `scripts/cli.py` to read the regulator's
[current prices](https://www.economicregulator.tas.gov.au/for-customers/current-regulated-prices).

```bash
python3 skills/tas-electricity-tariffs/scripts/cli.py --json
python3 skills/tas-electricity-tariffs/scripts/cli.py --tariff 93 --json
python3 skills/tas-electricity-tariffs/scripts/cli.py --tariff FIT --json
```

- Omit the code for both tables. Common residential tariffs are 31, 32,
  41, 61 and 93. Business tariffs are 22, 23 and 94. Keep any restrictions
  on new connections with each result. The regulator lists additional
  [approved prices](https://www.economicregulator.tas.gov.au/electricity/pricing/retail/pricing-approvals)
  outside these tables.
- Daily supply is Australian cents per day. Usage is cents per kWh
  **including GST**. Tariff 22 has quarterly blocks. FIT is the regulated
  solar export rate in cents per kWh **excluding GST**.
- Keep the printed AEST and daylight saving (ADST) periods and any warning.
  Tariff 93 has shown overlapping daylight hours on weekdays. Do not select
  a rate for a conflicting hour. No bills or eligibility decisions.
- Output is JSON, compact with `--json`. latest_data is the listed financial
  year. The local date check uses Australia/Hobart. Retrieval is UTC.

## Terms

Credit the Office of the Tasmanian Economic Regulator.
[Copyright notice](https://www.economicregulator.tas.gov.au/Pages/Disclaimer-and-Copyright.aspx)
permits downloading, printing and reproduction for non-commercial purposes.
Seek permission for other uses unless separately permitted by law.
See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for one live query.
