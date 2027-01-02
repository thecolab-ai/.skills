---
name: nz-host-standard-costs
description: "Look up Inland Revenue's New Zealand standard costs per boarder or home-stay student per week and per short-stay room per night for homeowners and other hosts. Includes the published income year and conditions. No tax calculation, flatmate costs or eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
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
  thecolab.source_url: "https://www.ird.govt.nz/property/renting-out-residential-property/residential-rental-income-and-paying-tax-on-it/rules-for-working-out-rental-income-and-expenses/standard-cost-method-for-boarders-and-home-stay-students"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# IRD standard costs for hosts

Read the rates and conditions on the [private boarding and home-stay page](https://www.ird.govt.nz/property/renting-out-residential-property/residential-rental-income-and-paying-tax-on-it/rules-for-working-out-rental-income-and-expenses/standard-cost-method-for-boarders-and-home-stay-students)
or [short-stay page](https://www.ird.govt.nz/property/renting-out-residential-property/residential-rental-income-and-paying-tax-on-it/rules-for-working-out-rental-income-and-expenses/short-stay-standard-cost-for-renting-out-your-home-or-its-rooms).

```bash
python3 skills/nz-host-standard-costs/scripts/cli.py boarders
python3 skills/nz-host-standard-costs/scripts/cli.py short-stay --json
```

`home-stay` and `homestay` select `boarders`. The commands accept case,
quote and dash variants. Add `--json` for structured output. Each reads one
page and reports the income year printed there. Rates are published in arrears.
Do not carry them forward. The boarding rate is NZD per person per week and
excludes separate housing and transport costs. For short stays, keep the
homeowner and non-homeowner amounts distinct and quote NZD per room per night.

For boarders, `meta.cost_examples` groups expenses by weekly, annual
housing and annual transport costs. `meta.rate_timing` gives the usual
publication timing. For short stays, `meta.application` and `meta.records`
give IRD’s published notes on expenses, income and records.

Report any `meta.skipped` count and categories in `meta.skipped_rows`.
Report the income year, unit, relevant IRD conditions (`meta.conditions`),
source URL, page update (`meta.latest_data`) and UTC retrieval time.
Do not decide eligibility, calculate tax or use the figures as market rents.
See [source notes](references/source-notes.md) for limitations and error codes.

Run `scripts/test_contract.py` with Python for offline checks or
`scripts/smoke_test.py` for fixture and live checks.

Fixtures and results adapt Inland Revenue material, © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[IRD copyright conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
require accuracy and acknowledgement and prohibit derogatory or misleading use.
Branding, imagery and third-party material are excluded.
