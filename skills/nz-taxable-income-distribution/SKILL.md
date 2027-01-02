---
name: nz-taxable-income-distribution
description: "Look up how many New Zealand taxpayers are in each taxable income band, with the taxable income and income tax reported for that band, from Inland Revenue figures for 2001 to 2024. Use for \"how many people earn over $200,000\", \"how much tax do people on $60,000 pay in total\", \"what income puts you in the top 10% or top 1%\", \"income by age group\" or \"total personal income tax by year\". Covers individuals nationally by March tax year. Not household income, regions, sex, ethnicity, wages alone, tax rates or a personal tax calculation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "statistics"
  thecolab.source_owner: "Inland Revenue, republished by Figure.NZ"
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
  thecolab.source_url: "https://figure.nz/table/R9wuqbMnwiIW7PA2"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ taxable income distribution

How many people Inland Revenue counts in each yearly income band, their total taxable income and the income tax on it.
Inland Revenue blocks automated reading of its own site, so this uses the copy of its workbook that Figure.NZ publishes.

## Commands

```bash
python3 skills/nz-taxable-income-distribution/scripts/cli.py bands --income 99500
python3 skills/nz-taxable-income-distribution/scripts/cli.py bands --from 200001 --grouped --json
python3 skills/nz-taxable-income-distribution/scripts/cli.py bands --year 2019 --json
python3 skills/nz-taxable-income-distribution/scripts/cli.py percentiles
python3 skills/nz-taxable-income-distribution/scripts/cli.py ages --year 2024
python3 skills/nz-taxable-income-distribution/scripts/cli.py age-bands --income 70000 --json
python3 skills/nz-taxable-income-distribution/scripts/cli.py years
```

| Command | Answers | Years |
|---|---|---|
| `bands` | people, taxable income and tax in each band | 2001 on; `--grouped` latest only |
| `percentiles` | income at the top of each tenth, and each hundredth of the top tenth | 2019 on |
| `ages` | people, taxable income and tax by age group | 2019 on |
| `age-bands` | number of people by age group in each band | latest |
| `years` | national totals | 2001 on |

`--income` finds the one band holding that income. `--from` and `--to` return every band that touches the range. All
commands take `--json`. Each run makes two requests and waits 5 seconds between them, as the site asks.

## Answering

- **Say the year.** The latest is the tax year to 31 March in `meta.latest_data`, usually two years behind. Read out
  `meta.next_release` when it says newer figures may exist.
- **Do not compare 2018 and earlier with 2019 and later.** About 418,000 more people are counted from 2019, mostly
  because small interest and dividend incomes were added.
- Money is in **millions of dollars for the whole band**, not per person.
- `tax_nzd_million` is the tax scale applied to the income, before donation credits and Working for Families.
- To count people above an amount, add up `people` for the bands, using the `--grouped` bands to $300,000 or the detailed ones.
- PIE income, such as KiwiSaver earnings, is not included. People with a loss are in `nil`.
- `PARTIAL ANSWER`, or `meta.partial`, names bands that could not be read. Say so.

## Terms

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) on the table. Credit Inland Revenue and Figure.NZ
([terms](https://figure.nz/get-involved/our-terms)).

## Resources

- `scripts/cli.py`, `scripts/taxbands.py`, `scripts/skillbase.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md`: layout and traps
