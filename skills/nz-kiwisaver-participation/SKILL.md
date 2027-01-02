---
name: nz-kiwisaver-participation
description: "Look up how many KiwiSaver members actually contribute, what contribution rate they are on (3%, 3.5%, 4%, 6%, 8%, 10% or none), and how many qualified for the full, part or no government contribution by age or income group. Inland Revenue national counts for years ended 30 June. No membership totals by age, dollars paid in, withdrawals, savings suspensions, providers, fund returns, one person's account or advice on a rate."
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
  thecolab.source_url: "https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/datasets"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# KiwiSaver: who contributes and at what rate

Reads four sheets of the annual workbook that Inland Revenue links from its
[KiwiSaver datasets page](https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/datasets).

Run from this directory:

```bash
python3 scripts/cli.py contributed --from 2021
python3 scripts/cli.py rates
python3 scripts/cli.py rates --rate 3.5% --json
python3 scripts/cli.py government
python3 scripts/cli.py government --age 30
python3 scripts/cli.py government --income 72000 --json
python3 scripts/cli.py government --by income
```

## Reading the answer

- All figures are counts of members for years ended 30 June. `--year`, `--from` and `--to` work on
  `contributed` (from 2021) and `rates` (from 2020). `government` is for the latest year only.
- **Two different "no contribution" counts.** `contributed` counts payments through Inland Revenue
  or a provider. `rates` counts only pay deductions, so its "No contribution" is larger. For "how many
  members do not contribute", use `contributed` and say what it counts.
- "Did not contribute" includes children, retired people, people overseas and people on a savings
  suspension. It is not a count of people who chose to stop.
- In 2026 the default rate went from 3% to 3.5% on 1 April. `source_notes` explains who is still on 3%.
- `government`: full, partial or no government contribution. The age and income groups are as published;
  `--income` is matched to income in the tax year given as `income_tax_year`.

## What to tell the person

- Give the period, the unit, "Inland Revenue" and the `source_url`, and say when it was retrieved.
- Pass on every entry in `meta.warnings`, such as a saved copy or old figures.
- If `meta.partial` is true, `partial_reasons` says what is missing. Say so.
- `value` null with `not_published` is unknown, not zero.
- For membership by age use `nz-kiwisaver-members`, for dollars paid in `nz-kiwisaver-contributions`, and
  for savings suspensions `nz-kiwisaver-suspensions`.

## Source and terms

- Inland Revenue statistics, under
  [CC BY 4.0 New Zealand](https://www.ird.govt.nz/about-us/tax-statistics/licensing). When you republish
  them, say: "This work is based on Inland Revenue's Tax Statistics which are licensed by Inland Revenue
  for re-use under the Creative Commons Attribution 4.0 New Zealand Licence." Do not use its logo.
- Each workbook is downloaded once and kept for 24 hours.

See [source notes](references/source-notes.md). `scripts/test_contract.py` checks the
skill offline and `scripts/smoke_test.py` adds one live question.
