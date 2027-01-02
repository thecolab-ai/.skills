---
name: nz-corrections-sentence-starts
description: "Look up how many prison sentences, custodial remands, community sentences (home detention, community work, supervision) and post-prison orders (parole, release conditions) started in New Zealand each June year, 1999 to 2024, with offence, sentence length, age, sex and ethnicity. Use for \"how many people were sent to prison in 2024\", \"how many people started home detention\", \"remands for burglary\", \"how many short prison sentences\" or \"parole orders by offence\". Counts new periods started, not people held now. Not the current prison population, court convictions, crime reports, named offenders or reoffending rates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Department of Corrections and Stats NZ, republished by Figure.NZ"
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
  thecolab.source_url: "https://figure.nz/table/a92lzpRKmyZ4b4lR"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Corrections sentence starts

How many prison sentences, custodial remands, community sentences and post-prison orders started each June year.
Source: Corrections and Stats NZ tables, in the copy Figure.NZ publishes.

## Commands

```bash
python3 skills/nz-corrections-sentence-starts/scripts/cli.py prison --by length
python3 skills/nz-corrections-sentence-starts/scripts/cli.py prison --offence burglary --sex female --json
python3 skills/nz-corrections-sentence-starts/scripts/cli.py remand --by offence --year 2024 --json
python3 skills/nz-corrections-sentence-starts/scripts/cli.py community
python3 skills/nz-corrections-sentence-starts/scripts/cli.py community --type "home detention" --json
python3 skills/nz-corrections-sentence-starts/scripts/cli.py post-prison --type parole
```

| Command | Answers |
|---|---|
| `prison`, `remand` | 1999 to 2024. Filter with `--offence`, `--length`, `--age`, `--sex`, `--ethnicity`, `--year`, in any mix. Split with `--by` one of those (latest year unless `--year`), or by year (default) |
| `community` | 2024 by type (default), `--by offence` or `--by age` (age and sex); `--by sex` since 1999; `--type NAME` for one type since 2014 |
| `post-prison` | 2024 by type (default); `--by sex` since 2003; `--type NAME` for one type by offence in 2024 |

Filters take a published name or part of one; macrons are optional. An unknown or unclear value is an error that lists
the choices. All commands take `--json`. A run takes 10 to 40 seconds: the site asks for 5 seconds between requests, the
prison and remand files are about 27 MB, and a busy reply is retried twice.

## Answering

- **The newest year here is June 2024. Say so.** Stats NZ has later figures, in a
  [release of 23 April 2026](https://www.stats.govt.nz/information-releases/prison-sentence-remand-and-post-prison-community-sentence-and-completed-community-work-offender-population-statistics-2025-calendar-year/),
  which this skill cannot read.
- **These are starts, not people, and not how many are in prison now.** One person can start several in a year.
- Years end 30 June: 2024 means July 2023 to June 2024.
- Counts are rounded to multiples of 3, so parts may not add up to the total.
- `not_listed` means the source has no row for that combination: no starts, or too few to show. Do not say zero.
- "All" is the published total. Prison length is what was imposed; remand length is time spent.
- Community and post-prison breakdowns are only those Figure.NZ has charted. The full files are too big to read here, so
  ethnicity or an offence within home detention cannot be answered.
- Counts are not rates. Do not use them alone to compare groups or judge policy.

## Terms

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) on the tables. Credit the Department of Corrections, Stats NZ
and Figure.NZ ([terms](https://figure.nz/get-involved/our-terms)).

## Resources

- `scripts/cli.py`, `scripts/starts.py`, `scripts/skillbase.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md`: tables, layout and checks
