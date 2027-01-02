---
name: au-study-loan-rates
description: "Australian HELP, HECS-HELP and other study loan compulsory repayment thresholds by income year and 1 June indexation rates by calendar year. Read ATO bands, marginal or total-income wording and revised indexation rates. No repayment calculation, payroll withholding or personal balances."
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
  thecolab.source_url: "https://www.ato.gov.au/tax-rates-and-codes/study-and-training-loan-minimum-repayment-income-and-rates"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian study and training loan rates

Use Python 3.10+ and Australia/Sydney time zone data from the library root.
Choose the type of rate and year explicitly. Each call reads a single ATO page.

```bash
python3 skills/au-study-loan-rates/scripts/cli.py repayment 2026-27 --json
python3 skills/au-study-loan-rates/scripts/cli.py repayment 2024-25
python3 skills/au-study-loan-rates/scripts/cli.py indexation 2024 --json
```

- [Compulsory repayment](https://www.ato.gov.au/tax-rates-and-codes/study-and-training-loan-minimum-repayment-income-and-rates)
  takes an Australian income year (July to June). Quote every AUD repayment
  income band and the full repayment text. Repayment income can differ
  from taxable income. Through 2024–25 the rate applies to total repayment
  income. From 2025–26 preserve the marginal wording and the highest band's
  explicit reference to total repayment income.
- [Indexation](https://www.ato.gov.au/tax-rates-and-codes/study-and-training-support-loans-indexation-rates)
  takes a calendar year. Report the 1 June rate for the part unpaid for
  more than 11 months. Preserve revisions. A percentage marked previously
  is superseded.
- Both pages cover HELP, VSL, SFSS, SSL, ABSTUDY SSL and AASL. Use the exact
  requested year. Missing years return errors. Never estimate a personal
  payment, adjustment or withholding amount.
- Include the caption, basis, source link and ATO page update date
  (`meta.latest_data`). Dates have no time of day. `retrieved_at` is UTC.
  `total` counts rows in the selected schedule or indexation year. No paging.
  See [source notes](references/source-notes.md) for checks and error codes.

© Australian Taxation Office for the Commonwealth of Australia. The
[ATO copyright notice](https://www.ato.gov.au/about-ato/using-our-website/copyright-notice)
permits copying, adaptation, modification, transmission and distribution
without suggesting ATO or Commonwealth endorsement. Results filter by year
and normalise whitespace.
