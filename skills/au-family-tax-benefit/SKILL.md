---
name: au-family-tax-benefit
description: "Look up Australian Family Tax Benefit (FTB) Part A fortnightly base and maximum rates per child and Part B maxima by youngest child for each family. No annual supplements, eligibility assessment or payment estimates."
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
  thecolab.source_url: "https://www.servicesaustralia.gov.au/family-tax-benefit-part-payment-rates?context=22151"
  thecolab.allowed_domains: "www.servicesaustralia.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Family Tax Benefit fortnightly rates

Run from the skill folder with Python 3.10+ and time zone data.
Each invocation makes one uncached public GET. Allow at least 10
seconds between requests to Services Australia per robots.txt.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --part B
```

Choose one part. Both support text or `--json`.

- [Part A](https://www.servicesaustralia.gov.au/family-tax-benefit-part-payment-rates?context=22151)
  is the default (`--part A`). Report the base rate and separate
  maxima per eligible child. The base is no guaranteed minimum.
  Keep the study condition for ages 16 to 19.
- [Part B](https://www.servicesaustralia.gov.au/family-tax-benefit-part-b-payment-rates?context=22151)
  gives maxima per family by age of the **youngest** child.
  Include the Parental Leave Pay restriction.

Quote the AUD amount per fortnight with its basis, age conditions and
notice. Include the source URL, page update date, UTC retrieval time
and returned versus expected counts. Report skipped and missing rates
as unknown. Do not combine parts, estimate payments or assess
eligibility. Annual supplements and income thresholds are outside scope.

Credit Services Australia, © Commonwealth of Australia. The [copyright
terms](https://www.servicesaustralia.gov.au/copyright?context=22) apply
CC BY 4.0 except where noted, excluding the Coat of Arms, logo, protected
names and symbols, Commonwealth trade marks, images and third-party material.
Data and fixtures are extracts with filtering and reformatting.
See [source notes](references/source-notes.md) for checks.
