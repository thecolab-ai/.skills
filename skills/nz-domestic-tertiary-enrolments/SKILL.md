---
name: nz-domestic-tertiary-enrolments
description: "How many domestic students were enrolled at a New Zealand university, polytechnic or wānanga, by qualification level (certificates, bachelor's, master's, doctorates) and by ethnic group, for each calendar year since 2016. Use for questions such as how many domestic bachelor's students the University of Auckland had last year, which university has the most domestic students, or how many Māori students study at Ara. Not for international students (nz-international-students), subjects or courses, single private training establishments, workplace training, completions, fees or student loans."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Ministry of Education, via Figure.NZ"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://figure.nz/table/ivFVQB4WnSXttlXS"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ domestic tertiary enrolments

Yearly counts of domestic students at each public tertiary provider, from the
Ministry of Education's provider-based enrolments workbook. Python standard
library only; no key.

```bash
python3 skills/nz-domestic-tertiary-enrolments/scripts/cli.py enrolments --provider "University of Auckland" --json
python3 skills/nz-domestic-tertiary-enrolments/scripts/cli.py enrolments --provider AUT --level bachelors --from 2021 --json
python3 skills/nz-domestic-tertiary-enrolments/scripts/cli.py enrolments --subsector universities --level total --json
python3 skills/nz-domestic-tertiary-enrolments/scripts/cli.py ethnicity --provider "Ara Institute of Canterbury" --group Māori --json
python3 skills/nz-domestic-tertiary-enrolments/scripts/cli.py providers
```

- `enrolments` gives domestic students by qualification level at one provider
  (`--provider`), or at each provider of a subsector (`--subsector`). With
  neither, it gives all providers together.
- `ethnicity` gives the same for one ethnic group (`--group`) or all of them.
- `providers` lists the names that work, with the totals such as
  `All universities` and `All private training establishments`.
- `--level` takes a level as the source names it, or `bachelors`, `masters`,
  `doctorates`, `total`. The default is every level.
- Years are calendar years. Default is the latest; use `--year`, or `--from`
  and `--to`.

## Read the figures correctly

- `Total people` is the published count of people. **Do not add up** levels,
  providers, subsectors or ethnic groups: a student is counted once in each that
  applies, and once in the total.
- Counts are rounded to the nearest 5 for privacy. A 0 can mean one or two people.
- Counted: anyone enrolled at any time in the year in a formal qualification of
  more than about one week's full-time study. Not counted: non-formal courses
  and on-job industry training.
- Private training establishments are published only as one total, which covers those
  with government tuition funding, Youth Guarantee programmes, or students with loans or
  allowances. `All providers` includes only those too.
- Domestic means New Zealand and Australian citizens and permanent residents.
- Providers that merged are shown under today's name for all years (Ara,
  Toi Ohomai, Whitireia & WelTec). Universities also teach at several campuses:
  the counts are not by place.
- The Ministry revises earlier years, so figures can differ from older reports.

## Answers

JSON is `{meta, results}`. `meta` has the table's address, the workbook address,
the release month, the end date of the data, the retrieval time (UTC), the
licence, and `warnings`. `edition_confirmed: false` with a warning means the
search on Figure.NZ could not settle which edition is newest. `partial: true`
with `skipped` means odd cells were left out. An unknown provider, level, group
or year is an error (exit 2) that lists the choices.

Each run makes two requests, five seconds apart (the site's crawl delay).

Credit "Ministry of Education, via Figure.NZ" (CC BY 4.0). See
[references/source-notes.md](references/source-notes.md) for the source and its
limits. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.
