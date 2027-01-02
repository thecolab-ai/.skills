---
name: nz-school-roll-history
description: "Count students and schools in New Zealand on 1 July each year since 1996, from the Ministry of Education. Gives the total school roll and number of schools for the country, a region, a district or an Auckland local board, and national counts by year level, age, ethnicity, gender, school type, authority (state, integrated, private, charter) and equity index band. Use for how many students or schools Hamilton has, or how rolls have changed. Not for one school's roll, finding a school, zones, class sizes, attendance, results, or roll forecasts."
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
  thecolab.source_url: "https://figure.nz/table/j7qQUtTShcAw5N5R"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand students and schools, year by year

How many students and schools there were on 1 July each year since 1996, read with `scripts/cli.py`.

```bash
python3 scripts/cli.py area
python3 scripts/cli.py area --district Hamilton --year 2016-2026
python3 scripts/cli.py area --region all --count schools
python3 scripts/cli.py area --district Auckland --count students
python3 scripts/cli.py breakdown --by year-level
python3 scripts/cli.py breakdown --by equity-band --year 2023-2026
python3 scripts/cli.py breakdown --by authority --group charter --count schools --json
```

- `--count`: `students`, `schools` or `both` (default).
- `--year`: `latest` (default), `all`, `2019` or `2015-2026`.
- `--by`, for New Zealand only: `school-type`, `authority`, `sector`, `school-gender`, `urban-rural` (from 2021) and `equity-band`
  (from 2023) count students and schools. `year-level`, `age`, `ethnicity` (from 2007) and `gender` count students only.
- `--district` also takes an Auckland local board. `--district Auckland` gives all of Auckland.
- Every command takes `--json`.

## Reading the answer

- Students are counted **where their school is**, not where they live.
- The roll includes international fee-paying and part-time students. `Not Applicable` areas are mainly the Correspondence School.
- `--district all` lists each Auckland local board and an Auckland total. Don't add both.
- A student counts in every ethnic group they belong to, so ethnic groups add to more than the roll.
- **A change in the number of schools is a net change.** The figures don't show which schools opened, closed or merged.
- A blank in the source is returned as no value, and the note says when the sheet's other rows show it means none.
- Ethnic groups in 2007 add to less than the roll, so that year is incomplete. A warning says so.
- Students and schools come from two tables. If one can't be read, the other is still returned and marked `PARTIAL`.

For one school's details or current roll, use a school directory such as the `nz-schools` skill.

## Source and terms

Ministry of Education data, republished by Figure.NZ under CC BY 4.0. Credit both. Each answer gives the table links, editions,
release dates and retrieval times. The first command takes about 20 seconds because figure.nz asks for a pause between requests.

`references/source-notes.md` covers addresses, terms, the cache and error codes. Run `scripts/test_contract.py` for the
offline checks and `scripts/smoke_test.py` for a live one.
