---
name: au-home-loan-sizes
description: "Australian average home loan sizes by state, territory and quarter from ABS Lending indicators. Look up original owner occupier or investor dwelling loan amounts in thousands of AUD. Excludes personal estimates, repayments, outstanding balances and interest rates."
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
  thecolab.source_url: "https://www.abs.gov.au/statistics/economy/finance/lending-indicators/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ABS average dwelling loan sizes

Run from the library root with Python 3.10+ and time zone data.

```bash
python3 skills/au-home-loan-sizes/scripts/cli.py owner --state NSW
python3 skills/au-home-loan-sizes/scripts/cli.py investor --quarter 2026-06 --state NT --json
python3 skills/au-home-loan-sizes/scripts/cli.py owner --quarter 2026-03 --json
```

- Choose `owner` for owner occupiers or `investor` for investors. Omit
  `--state` for all nine rows including the national average. Accepts AU,
  NSW, VIC, QLD, SA, WA, TAS, NT and ACT. All results fit one page.
- Specify the quarter by its last month or omit for the latest on the page.
  Each table has its own history from `first_quarter` through `latest_data`.
  Give the requested `quarter`, borrower type, release date and source.
  If `release_due` is true in Australia/Sydney the page may be stale.
  Retrieval time is UTC.
- Quote `average` in **thousands of Australian dollars**, as published
  (decimal string). These are original quarterly averages. They do not
  measure outstanding debt, median property prices or borrowing capacity.
  Report `returned` out of `total`. See [source notes](references/source-notes.md).

[ABS copyright and Creative Commons](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
covers these data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the Australian Bureau of Statistics, link source and licence and
identify changes. Exceptions include third-party content, microdata, trademarks,
logos and the Coat of Arms. Output normalises names and numbers.
