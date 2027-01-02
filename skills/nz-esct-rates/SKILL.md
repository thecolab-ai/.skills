---
name: nz-esct-rates
description: "Read New Zealand employer superannuation contribution tax (ESCT) rates and threshold bands for employer contributions including KiwiSaver, from the latest Income Tax Act Schedule 1 Part D. No individual rate selection, payroll calculations or PAYE rates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Parliamentary Counsel Office"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.legislation.govt.nz/act/public/2007/97/en/latest/sections/DLM1523192/"
  thecolab.allowed_domains: "www.legislation.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Employer superannuation contribution tax

Read the current [Income Tax Act 2007, Schedule 1 Part D, clause 1, table 1](https://www.legislation.govt.nz/act/public/2007/97/en/latest/sections/DLM1523192/#DLM1523216).
NZ Legislation can return empty pages on cloud servers. Use a home connection.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --json
```

Return all ESCT threshold bands in NZD with the statutory decimal rate per
dollar and its percentage equivalent. Include the table instructions
in `meta.basis`. The table refers to the last dollar of the ESCT rate
threshold amount. Do not equate that amount with salary alone.

Only the basic rate table for section RD 67(a) is covered. No threshold
amount determination, employer or employee contribution percentage,
special cases, personal tax choice, PAYE treatment or payroll calculation.
See [Inland Revenue's ESCT guidance](https://www.ird.govt.nz/employing-staff/deductions-from-income/employer-superannuation-contriibution-tax-esct).

Report any partial coverage and named skipped rows. Cite the clause link,
Act version date (`meta.latest_data`), table replacement date and UTC
retrieval timestamp separately. Both legislation dates use New Zealand
calendar dates. This is a current version lookup only.

[PCO copyright](https://www.legislation.govt.nz/copyright/) states that
New Zealand legislation has no copyright. Separate rights can apply to
material incorporated by reference. Other site content is generally Crown
copyright CC BY. Attribute the source and preserve context.
[Terms](https://www.legislation.govt.nz/terms-of-use/) explain the status
of website aids. See [source notes](references/source-notes.md).

Run `scripts/test_contract.py` with Python for offline checks or
`scripts/smoke_test.py` for fixtures and one live request.
