---
name: au-health-safety-nets
description: "Look up Australian Medicare Safety Net and PBS Safety Net thresholds by published calendar year, including gap versus out-of-pocket costs, benefit caps and before and after medicine charges. No individual eligibility, spending balance or claims."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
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
  thecolab.source_url: "https://www.servicesaustralia.gov.au/what-are-medicare-safety-nets-thresholds?context=22001"
  thecolab.allowed_domains: "www.servicesaustralia.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Medicare and PBS Safety Net thresholds

Run from this directory using Python 3.10+ and system time zone data.
Each command makes one public GET without login or cache. Allow at
least 10 seconds between Services Australia requests per robots.txt.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --scheme pbs
```

Choose one scheme per lookup. Both support text and JSON.

- The default `--scheme medicare` reads [Medicare Safety Nets](https://www.servicesaustralia.gov.au/what-are-medicare-safety-nets-thresholds?context=22001).
  Report each group's threshold, which costs count and the benefit
  wording including any caps. Preserve gap versus out-of-pocket amounts
  and schedule fee versus actual costs. Use the notice for the published
  definition of verified payments and the annual threshold date.
- Use `--scheme pbs` for the [PBS Safety Net](https://www.servicesaustralia.gov.au/pbs-safety-net-thresholds?context=22016).
  Report each group's threshold and medicine charges before and with a
  Safety Net card. Preserve the usual reset date, card application
  requirement and brand premium caveat in the notice.

In December a next-year schedule may appear early. An older schedule
may still be listed. Always quote the published year and warning.
If the year differs, current thresholds are unknown.

Keep the two schemes separate. Include the calendar year, AUD units,
notice, page update date (`latest_data`), UTC retrieval time, URL and
returned versus expected groups. If partial, report skipped entries
and missing groups as unknown. Do not assess eligibility, estimate
reimbursements or infer an individual's spending.

Credit Services Australia, © Commonwealth of Australia. The [copyright
terms](https://www.servicesaustralia.gov.au/copyright?context=22) apply
CC BY 4.0 except where noted, excluding the Coat of Arms, logo, protected
names and symbols, Commonwealth trade marks, images and third-party material.
Data and fixtures are extracts with filtering and reformatting.
See [source notes](references/source-notes.md) for checks.
