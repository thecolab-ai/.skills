---
name: nz-school-stand-downs
description: "Look up yearly stand-downs from New Zealand schools: the number of cases and the age-standardised rate per 1,000 students, from the Ministry of Education. Covers the country, each region, district and Auckland local board since 2000, and national figures by ethnicity, gender, reason and school equity index. Use for how many students were stood down in Waikato, or whether stand-downs are rising. Not for suspensions, exclusions, expulsions, one school's record, private schools, or advice on being stood down."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "education"
  thecolab.source_owner: "Ministry of Education"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://figure.nz/table/NhzacdYKNl0k600b"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Stand-downs from New Zealand schools

Yearly stand-down cases and rates, read with `scripts/cli.py`. A stand-down is a school removing a student for a few days.

```bash
python3 scripts/cli.py area
python3 scripts/cli.py area --region Waikato --year 2015-2025
python3 scripts/cli.py area --district Hamilton --measure cases
python3 scripts/cli.py area --region all --measure rate
python3 scripts/cli.py breakdown --by ethnicity --measure rate
python3 scripts/cli.py breakdown --by reason --measure cases --json
```

- `--measure`: `rate`, `cases` or `both` (default).
- `--year`: `latest` (default), `all`, `2019` or `2015-2025`. Areas, gender and reason start in 2000, ethnicity in 2018 and the
  equity index in 2019.
- `--by`: `ethnicity`, `gender`, `reason`, `equity-group` or `equity-band`, for New Zealand only.
- Districts split Auckland into local boards. For all of Auckland use `--region Auckland`.
- Every command takes `--json`.

## Reading the answer

- **Cases are stand-downs, not students.** A student stood down twice counts twice.
- **Compare areas or years by rate.** The rate is per 1,000 students and age-standardised, so it won't equal cases divided by
  students. Every edition recalculates past rates, so don't mix rates from two editions.
- The area is where the **school** is.
- A student counts in every ethnic group they belong to, so ethnic groups add to more than the total.
- Small areas swing a lot: one case gives the Chatham Islands (`Area Outside Region`) a rate of 22.
- The Ministry says stand-downs show how schools respond, and are not a measure of student behaviour.
- State, state-integrated and charter schools only. Private schools are left out.
- Suspensions, exclusions and expulsions are separate and not covered.

## Source and terms

Ministry of Education data, republished by Figure.NZ under CC BY 4.0. Credit both. Each answer gives the table link, edition,
release date and retrieval time. The first command takes about 8 seconds because figure.nz asks for a pause between requests.

`references/source-notes.md` covers addresses, terms, the cache and error codes. Run `scripts/test_contract.py` for the
offline checks and `scripts/smoke_test.py` for a live one.
