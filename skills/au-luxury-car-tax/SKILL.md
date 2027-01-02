---
name: au-luxury-car-tax
description: "Australian luxury car tax (LCT) thresholds for fuel-efficient and other vehicles by financial year. Read the ATO rate and fuel-efficiency definition including the July 2025 transition. No liability calculation, vehicle classification or depreciation limits."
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
  thecolab.source_url: "https://www.ato.gov.au/tax-rates-and-codes/luxury-car-tax-rate-and-thresholds"
  thecolab.allowed_domains: "www.ato.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian luxury car tax

Read the [ATO thresholds and rate](https://www.ato.gov.au/tax-rates-and-codes/luxury-car-tax-rate-and-thresholds)
for the financial year of import, acquisition or sale. Use Python 3.10+ from the library root.

```bash
python3 skills/au-luxury-car-tax/scripts/cli.py 2026-27 --json
python3 skills/au-luxury-car-tax/scripts/cli.py 2024-25
python3 skills/au-luxury-car-tax/scripts/cli.py 2012-13 --json
```

- Report both GST-inclusive thresholds in AUD for the exact July–June year.
  Keep the published percentage separate. It concerns the amount over the
  threshold and exceptions apply. Never calculate tax or classify a vehicle.
- Include the [ATO fuel-efficiency rule](https://www.ato.gov.au/businesses-and-organisations/gst-excise-and-indirect-taxes/luxury-car-tax/definitions-luxury-car-tax)
  with its units, date change and both transition conditions. A financial
  year alone cannot determine which definition applies to a particular car.
- Return the two source URLs, page update dates (`latest_data` on `meta`
  and `meta.definitions`) and UTC retrieval times. The dates are page dates,
  separate from the year selected. Two public pages, no paging. One result
  out of `total` threshold rows. See [source notes](references/source-notes.md).

© Australian Taxation Office for the Commonwealth of Australia. The
[ATO copyright notice](https://www.ato.gov.au/about-ato/using-our-website/copyright-notice)
permits copying, adaptation, modification, transmission and distribution
without suggesting ATO or Commonwealth endorsement. Results filter by year
and normalise whitespace.
