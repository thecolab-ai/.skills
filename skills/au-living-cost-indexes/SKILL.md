---
name: au-living-cost-indexes
description: "Australian living cost changes by household type and quarter. Read quarterly and annual ABS Selected Living Cost Indexes for employees, age pensioners, other government transfer recipients, self-funded retirees and the combined PBLCI. No CPI, dollar budget or personal cost estimates."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Bureau of Statistics"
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
  thecolab.source_url: "https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/selected-living-cost-indexes-australia/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ABS Selected Living Cost Indexes

Read the national changes in living costs for the household groups in the
[ABS release](https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/selected-living-cost-indexes-australia/latest-release). Run from the library root with Python 3.10+.

```bash
python3 skills/au-living-cost-indexes/scripts/cli.py
python3 skills/au-living-cost-indexes/scripts/cli.py --group employee --quarter 2020-06 --json
python3 skills/au-living-cost-indexes/scripts/cli.py --group age-pensioner --quarter 2026-06
```

- Choose `employee`, `age-pensioner`, `other-transfer` (other government
  transfer recipients), `self-funded` (retirees) or `pblci` (Pensioner
  and Beneficiary Living Cost Index). Omit the group for all five. The
  combined PBLCI overlaps other groups. Do not sum the rows.
- Use the quarter's last month or omit for the latest on the page.
  Coverage runs from `first_quarter` to `latest_data` and may roll forward.
  Report the requested quarter, named index, change from the previous
  quarter and change from the same quarter a year earlier. Both changes
  are percentages (decimal strings). These figures do not estimate an
  individual budget or measure CPI.
- Include the source URL, release date and UTC retrieval time. Flag a
  possible stale release if `release_due` is true in Australia/Sydney.
  Report `returned` out of `total`. One page covers both comparisons.
  See [source notes](references/source-notes.md).

[ABS copyright and Creative Commons](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
covers these data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the Australian Bureau of Statistics, link source and licence and
identify changes. Exceptions include third-party content, microdata, trademarks,
logos and the Coat of Arms. Output normalises names and numbers.
