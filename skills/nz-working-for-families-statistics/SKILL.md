---
name: nz-working-for-families-statistics
description: "Look up how many New Zealand families got Working for Families tax credits each tax year from 2001, the average and total entitlement in dollars, by credit (Family Tax Credit, In-Work, Best Start, Minimum Family), by family income band and by number of children. Inland Revenue national statistics. No payment rates or thresholds, estimates of what one family would get, regions, ethnicity, benefits or how to apply."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Inland Revenue"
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
  thecolab.source_url: "https://www.ird.govt.nz/about-us/tax-statistics/working-for-families-statistics/working-for-families-statistics-datasets"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Working for Families: families and entitlements

Reads the statistics workbook that Inland Revenue links from its
[Working for Families datasets page](https://www.ird.govt.nz/about-us/tax-statistics/working-for-families-statistics/working-for-families-statistics-datasets).

Run from this directory:

```bash
python3 scripts/cli.py figures
python3 scripts/cli.py figures --measure families --credit "Best Start" --from 2019 --json
python3 scripts/cli.py figures --measure family-size --year 2025
python3 scripts/cli.py income --income 72000
python3 scripts/cli.py income --band total --from 2020 --json
python3 scripts/cli.py options
```

## Reading the answer

- A year is the **tax year ended 31 March** of that year. Without `--year`, the latest.
- `figures` measures: `families` (thousands), `average` (NZD a year per family getting that credit),
  `entitlement` (NZD millions), `children` (thousands) and `family-size` (thousands of families by
  number of children). Children are published from 2020.
- `--credit` takes FTC, IWTC, BSTC, MFTC, CTC or PTC, their full names, or `all`. Without it: any credit.
- **Do not add up credits.** A family can get several, so they come to more than the number of families.
- `income` lists family income bands from the 2020 tax year. `--income 72000` finds the band with that
  income. Families there are single families; entitlements are NZD millions for the whole band.
- `revision` says which figures are new or revised. Recent years change as families file returns.

## What to tell the person

- Give the period, the unit, "Inland Revenue" and the `source_url`, and say when it was retrieved.
- Pass on every entry in `meta.warnings`, such as a saved copy or old figures.
- If `meta.partial` is true, `partial_reasons` says what is missing. Say so.
- `value` null with `not_published` is unknown, not zero.
- An average is what families got overall. It is not what one family would get. For rates and thresholds
  use the `ird-wff-rates-nz` skill, and for a person's own entitlement ird.govt.nz.
- The two sheets round separately: the 2025 total is $3,308 million in one and $3,307 million in the other.

## Source and terms

- Inland Revenue statistics, under
  [CC BY 4.0 New Zealand](https://www.ird.govt.nz/about-us/tax-statistics/licensing). When you republish
  them, say: "This work is based on Inland Revenue's Tax Statistics which are licensed by Inland Revenue
  for re-use under the Creative Commons Attribution 4.0 New Zealand Licence." Do not use its logo.
- Each workbook is downloaded once and kept for 24 hours.

See [source notes](references/source-notes.md). `scripts/test_contract.py` checks the
skill offline and `scripts/smoke_test.py` adds one live question.
