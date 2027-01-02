---
name: nz-paid-parental-leave
description: "Look up New Zealand paid parental leave weekly maximum payments for employees and minimum and maximum rates for self-employed people by date. Includes IRD notes on multiple births and mixed employment income. Gross NZD amounts. No eligibility checks or individual calculations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Inland Revenue"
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
  thecolab.source_url: "https://www.ird.govt.nz/paid-parental-leave/working-out-your-entitlement/employees"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Paid parental leave payment limits

Use the [employee schedule](https://www.ird.govt.nz/paid-parental-leave/working-out-your-entitlement/employees)
or [self-employed schedule](https://www.ird.govt.nz/paid-parental-leave/working-out-your-entitlement/self-employed)
for published New Zealand paid parental leave limits.

```bash
python3 skills/nz-paid-parental-leave/scripts/cli.py employees
python3 skills/nz-paid-parental-leave/scripts/cli.py self-employed --on 2026-06-30 --json
python3 skills/nz-paid-parental-leave/scripts/cli.py self-employed --history
```

Omit `--on` for today in Pacific/Auckland. Use YYYY-MM-DD or select
`--history` for all published periods. Each schedule covers July to June,
including both endpoints. Group names accept case and dash variants,
including “self employed” and singular “employee”. Add `--json` to any lookup.

Keep the group, dates and weekly NZD amounts before tax together. The employee
page lists a maximum only. Never transfer the self-employed minimum to employees,
infer eligibility, or calculate a personal payment.

For twins or combined employment and self-employment income, use
`meta.multiple_births` or `meta.mixed_income` when present. These are current
page notes, with no historical effective dates. Include any `meta.warning`,
including the number and names of skipped entries.

Cite the IRD page, last update (`meta.latest_data`) and UTC retrieval timestamp.
See [source notes](references/source-notes.md) for coverage and errors.
Run `scripts/test_contract.py` with Python for offline checks or
`scripts/smoke_test.py` for fixtures and a live request.

Fixtures and results adapt Inland Revenue material, © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[IRD copyright conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
require accuracy and acknowledgement and prohibit derogatory or misleading use.
Branding, imagery and third-party material are excluded.
