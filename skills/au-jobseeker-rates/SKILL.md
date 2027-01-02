---
name: au-jobseeker-rates
description: "Look up Australian JobSeeker Payment maximum fortnightly rates and income cut-offs for single and partnered situations. Includes principal carer conditions and whose income the limit covers. No eligibility assessment or payment calculator."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Services Australia"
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
  thecolab.source_url: "https://www.servicesaustralia.gov.au/how-much-jobseeker-payment-you-can-get?context=51411"
  thecolab.allowed_domains: "www.servicesaustralia.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# JobSeeker Payment rates and income limits

Run from this directory using Python 3.10+ and system time zone data.
Each command makes one public GET without login or cache. Allow at
least 10 seconds between Services Australia requests per robots.txt.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --income --json
```

Omit `--json` for text. The default reads [maximum payments](https://www.servicesaustralia.gov.au/how-much-jobseeker-payment-you-can-get?context=51411).
These are taxable fortnightly guide amounts. Include the effective date
in `meta.effective_from` and the full situation including any exemptions.

Use `--income` for [maximum income before the payment reduces to zero](https://www.servicesaustralia.gov.au/income-test-for-jobseeker-payment?context=51411).
Keep `income_basis` with each amount. In particular, limits for your own,
your partner’s and combined income have different conditions. The page
gives no separate start date for the cut-offs. Report the working credit
and allowance caveats in `meta.notice`. The two pages classify situations
differently. Never join rows by position, estimate payments or assess
eligibility. This lookup omits taper tables and asset limits.

Include AUD per fortnight, the relevant source URL, page update date
(`latest_data`), UTC retrieval time and returned versus expected rows.
If `partial`, name skipped rows and missing situations as unknown.

Credit Services Australia, © Commonwealth of Australia. The [copyright
terms](https://www.servicesaustralia.gov.au/copyright?context=22) apply
CC BY 4.0 except where noted, excluding the Coat of Arms, logo, protected
names and symbols, Commonwealth trade marks, images and third-party material.
Data and fixtures are extracts with filtering and reformatting.
See [source notes](references/source-notes.md) for checks.
