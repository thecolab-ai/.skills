---
name: au-work-expense-rates
description: "Australian work expense deduction rates by income year. Look up ATO cents per kilometre for work-related car travel or the working from home fixed rate in cents per work hour. Published rates only, no eligibility checks, reimbursements or deduction calculations."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Taxation Office"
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
  thecolab.source_url: "https://www.ato.gov.au/individuals-and-families/income-deductions-offsets-and-records/deductions-you-can-claim/work-related-deductions/cars-transport-and-travel/motor-vehicle-and-car-expenses/expenses-for-a-car-you-own-or-lease/cents-per-kilometre-method"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian work expense rates

Run from the library root with Python 3.10+ and Australia/Sydney time zone data.
Specify an Australian income year (July to June).

```bash
python3 skills/au-work-expense-rates/scripts/cli.py car 2026-27 --json
python3 skills/au-work-expense-rates/scripts/cli.py car 2025-26
python3 skills/au-work-expense-rates/scripts/cli.py home 2025-26 --json
```

- [Car expenses](https://www.ato.gov.au/individuals-and-families/income-deductions-offsets-and-records/deductions-you-can-claim/work-related-deductions/cars-transport-and-travel/motor-vehicle-and-car-expenses/expenses-for-a-car-you-own-or-lease/cents-per-kilometre-method) returns
  Australian cents per work-related kilometre. The page also gives a per-car
  maximum (`meta.page_limit`). Its text has no separate effective date.
  Avoid inferring historical limits or combining the rate with other costs.
- [Working from home](https://www.ato.gov.au/individuals-and-families/income-deductions-offsets-and-records/deductions-you-can-claim/working-from-home-expenses/fixed-rate-method)
  returns Australian cents per work hour under the fixed rate method.
  Expenses included and record requirements can vary with the year.
- Quote the year, method, unit, source and page update date (`latest_data`).
  Retrieval time is UTC. Flag `page_over_year_old` if true. Each method has
  a single list and returns one matching year. The lists may end in different
  years. Never carry forward an earlier rate or estimate a claim.
  See [source notes](references/source-notes.md).

© Australian Taxation Office for the Commonwealth of Australia. The
[ATO copyright notice](https://www.ato.gov.au/about-ato/using-our-website/copyright-notice)
permits copying, adaptation, modification, transmission and distribution
without suggesting ATO or Commonwealth endorsement. Results filter by year
and normalise whitespace.
