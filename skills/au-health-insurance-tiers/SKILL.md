---
name: au-health-insurance-tiers
description: "Australian Medicare levy surcharge (MLS) income thresholds and rates by income year and private health insurance rebate tiers by premium date and age group. Published single and family tables only. No ordinary Medicare levy, eligibility or tax calculation."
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
  thecolab.source_url: "https://www.ato.gov.au/individuals-and-families/medicare-and-private-health-insurance/medicare-levy-surcharge/medicare-levy-surcharge-income-thresholds-and-rates"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Medicare levy surcharge and private health insurance rebate

Read one published ATO schedule with Python 3.10+ from the library root.
One public page per lookup, four tiers and no paging.

```bash
python3 skills/au-health-insurance-tiers/scripts/cli.py surcharge 2026-27
python3 skills/au-health-insurance-tiers/scripts/cli.py rebate 2026-03-31 --json
python3 skills/au-health-insurance-tiers/scripts/cli.py rebate 2026-04-01
```

- [Medicare levy surcharge](https://www.ato.gov.au/individuals-and-families/medicare-and-private-health-insurance/medicare-levy-surcharge/medicare-levy-surcharge-income-thresholds-and-rates)
  takes the July–June income year. Income for MLS purposes can differ from
  taxable income. Cover and exemption rules are outside this lookup.
- [Private health insurance rebate](https://www.ato.gov.au/individuals-and-families/medicare-and-private-health-insurance/private-health-insurance-rebate/income-thresholds-and-rates-for-the-private-health-insurance-rebate)
  takes the premium payment date. Use the exact effective period and the
  age bands for the oldest person covered. Rates can change in April while
  income thresholds follow the financial year. Missing periods return errors.
- Quote the caption, income year, AUD single and family bands, percentages,
  family dependent child condition, source and page update date
  (`meta.latest_data`). Dates are calendar dates. Retrieval is UTC.
  No tax, premium or entitlement calculation.
  See [source notes](references/source-notes.md).

© Australian Taxation Office for the Commonwealth of Australia. The
[ATO copyright notice](https://www.ato.gov.au/about-ato/using-our-website/copyright-notice)
permits copying, adaptation, modification, transmission and distribution
without suggesting ATO or Commonwealth endorsement. Results filter by period
and normalise whitespace.
