---
name: nz-homeschooling-numbers
description: "Look up how many children are homeschooled (home educated) in New Zealand, nationally or in a district, city or region, for each 1 July from 1998, with national counts by age, gender, ethnicity and years in homeschooling. Ministry of Education counts at 1 July. No single families, home education exemption applications, reasons for leaving school, Te Kura enrolments or school rolls."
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
  thecolab.source_url: "https://figure.nz/table/0zV4Vmt8SrMesuhB"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Homeschooling numbers

Reads the Ministry of Education's yearly homeschooling counts (taken on 1 July) from the
workbook republished by [Figure.NZ](https://figure.nz/table/0zV4Vmt8SrMesuhB).

Run from this directory:

```bash
python3 scripts/cli.py figures
python3 scripts/cli.py figures --area "Far North" --from 2021 --json
python3 scripts/cli.py figures --by region --year 2024
python3 scripts/cli.py figures --by age --label 9
python3 scripts/cli.py figures --by ethnicity --label Pacific
python3 scripts/cli.py options --json
```

## Reading the answer

- With no options: the New Zealand total for the latest year. Use `--year`, or `--from` and `--to`.
- `--area` takes a district, city or region. A name such as Wellington is both, so both rows come
  back, and `by` says which is which. Add `--by district` or `--by region` to get one.
- `--by` lists a whole breakdown: region, district, age, gender, ethnicity or duration (how long the
  student has been homeschooled). Age, gender, ethnicity and duration are for New Zealand only.
- **Auckland:** the district table still uses the seven councils that merged in 2010. Use the
  Auckland Region figure for all of Auckland.
- `value` null with `not_published` means that the source cell is blank. It is not zero.

## What to tell the person

- Give the period, the unit, the publisher and the `source_url`, and say when it was retrieved.
- Pass on every entry in `meta.warnings`: a saved copy, a possibly newer edition, or old figures.
- If `meta.partial` is true, `partial_reasons` says what is missing. Say so.
- **No rows is not zero.** It means that the source prints nothing for that combination.
- Counts of students on 1 July, not families, and not the rate per school-aged child. Te Kura
  (Correspondence School) students are not included.
- For how to apply for an exemption, or the allowance, say that this skill does not cover it.
- **Exit 5 with HTTP 503** means the site is asking for a pause: it answers 503 to downloads
  that come too close together. The CLI waits 20 seconds and tries again, twice at most. After that, try
  again in a minute. Never report it as "no figures".

## Source and terms

- Ministry of Education figures, republished by [Figure.NZ](https://figure.nz/table/0zV4Vmt8SrMesuhB) under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit both, as
  [Figure.NZ's terms](https://figure.nz/get-involved/our-terms) ask.
- `robots.txt` asks for five seconds between requests. The CLI keeps to that, also between
  runs, and saves each download for 24 hours. Do not loop over it to work around the wait.

See [source notes](references/source-notes.md). `scripts/test_contract.py` checks the
skill offline and `scripts/smoke_test.py` adds one live question.
