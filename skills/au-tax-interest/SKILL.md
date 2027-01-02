---
name: au-tax-interest
description: "Australian Taxation Office general interest charge (GIC) and shortfall interest charge (SIC) rates by date. Retrieve the quarterly schedule’s daily and annual percentages for late tax payments or amended assessments. No debt calculation or eligibility advice."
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
  thecolab.source_url: "https://www.ato.gov.au/tax-rates-and-codes/general-interest-charge-rates"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian tax interest charges

Look up a calendar date or Australian income year in the published
[general interest charge](https://www.ato.gov.au/tax-rates-and-codes/general-interest-charge-rates)
or [shortfall interest charge](https://www.ato.gov.au/tax-rates-and-codes/shortfall-interest-charge-rates)
schedule. Run with Python 3.10+ and Sydney zone data from the repository root.

```bash
python3 skills/au-tax-interest/scripts/cli.py gic 2026-12-31
python3 skills/au-tax-interest/scripts/cli.py sic 2027-01-01 --json
python3 skills/au-tax-interest/scripts/cli.py gic 2000-02-29 --json
python3 skills/au-tax-interest/scripts/cli.py GIC 2026-27 --json
```

- Use `gic` for the late payment rate schedule and `sic` for the shortfall
  schedule associated with amended assessments. Do not decide which
  charge applies, calculate amounts or infer remission.
- Use `YYYY-YY` or `YYYY-YYYY` for July–June quarters, newest first.
  Typographic dashes and upper-case charge codes work. Flag
  `complete_income_year=false` and each row's `future_quarter`. The
  schedule may cover only part of a year.
- Report the inclusive quarter, charge, annual and daily **percentages**
  exactly as published. JSON uses decimal strings with the percent sign
  removed. Do not convert a rate into a fraction or round a daily value.
- Include the source, page update (`latest_data`), UTC retrieval time and
  any future quarter or staleness warning. Calendar checks use Australia/Sydney.
  The ATO can publish the following quarter in advance. Dates beyond
  the published range are unknown. See [source notes](references/source-notes.md).

Report `meta.skipped_count` and `meta.skipped` whenever rows were skipped.

© Australian Taxation Office for the Commonwealth of Australia. The
[ATO copyright notice](https://www.ato.gov.au/about-ato/using-our-website/copyright-notice)
permits copying, adaptation, modification, transmission and distribution
without suggesting ATO or Commonwealth endorsement. Results filter by year
and normalise whitespace.
