---
name: au-company-tax-rates
description: "Australian company tax rates by income year from 2021–22. Retrieve the ATO general company rates and both not-for-profit company schedules, including base rate entities and taxable income notes. Excludes specialist regimes, eligibility and tax calculations."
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
  thecolab.source_url: "https://www.ato.gov.au/tax-rates-and-codes/company-tax-rates"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian company tax schedules

Use the [ATO company tax rates index](https://www.ato.gov.au/tax-rates-and-codes/company-tax-rates)
and a specific annual page. Run with Python 3.10+ and Australia/Sydney
zone data from the repository root.

```bash
python3 skills/au-company-tax-rates/scripts/cli.py 2025-26
python3 skills/au-company-tax-rates/scripts/cli.py 2022-23 --json
```

- Supply an income year from 2021–22 with a separate schedule linked by
  the ATO. An absent year is unknown. Never carry rates forward.
- Report the three tables separately. Keep the general company categories,
  the not-for-profit company bands and the distinct not-for-profit base
  rate entity bands with their respective **notes**. Income is in AUD.
  Rates are percentage strings or the literal Nil. A rate can apply only
  to part of the income in a band. Always include the published wording.
- Do not infer tax status, determine eligibility, calculate tax or use
  these schedules for specialist regimes such as insurers, credit unions
  or the global minimum tax.
- Cite the annual source, income year, page publication or update date
  (`latest_data` with `date_label`) and UTC retrieval time. One index and
  one annual page, no paging. Totals count the three covered schedules.
  See [source notes](references/source-notes.md).

© Australian Taxation Office for the Commonwealth of Australia. The
[ATO copyright notice](https://www.ato.gov.au/about-ato/using-our-website/copyright-notice)
permits copying, adaptation, modification, transmission and distribution
without suggesting ATO or Commonwealth endorsement. Results filter by year
and normalise whitespace.
