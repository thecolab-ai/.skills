---
name: nz-donation-tax-credits
description: "How much New Zealanders give to charity through donation tax credit claims (the donation rebate): number of claims, amount donated, credit paid and average credit for each tax year since 2004, and donations to schools, religious and other organisations, by the donor's income band, and through payroll giving. Use for questions such as how much people donated last year, or how much went to churches or schools. Not for checking whether a charity has donee status (charities-services-nz has the register), claiming or working out your own credit, or donations nobody claimed for."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Inland Revenue"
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
  thecolab.source_url: "https://www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/dtc/donation-tax-credit-statistics-datasets"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ donation tax credits

Yearly national figures from Inland Revenue's donation tax credit statistics
workbook. Python standard library only; no key.

```bash
python3 skills/nz-donation-tax-credits/scripts/cli.py totals --json
python3 skills/nz-donation-tax-credits/scripts/cli.py totals --from 2016 --json
python3 skills/nz-donation-tax-credits/scripts/cli.py recipients --from 2021 --json
python3 skills/nz-donation-tax-credits/scripts/cli.py income --type religious --json
python3 skills/nz-donation-tax-credits/scripts/cli.py payroll --json
```

- `totals` gives claims, amount donated (from 2012), credit paid and the average
  credit per claim, from 2004.
- `recipients` gives donations to schools and kindergartens, religious
  organisations and other organisations, from 2012.
- `income` gives the same by the donor's taxable income, from 2020.
- `payroll` gives payroll giving: employers, employees, donations and credits,
  from 2011.
- `--type` takes `schools`, `religious` or `other`.
- A year is the year ended 31 March: 2025 is April 2024 to March 2025. Default is
  the latest; use `--year`, or `--from` and `--to`.

## Read the figures correctly

- **A donation is not the credit.** Donated is what people gave; credit paid is
  what Inland Revenue gave back.
- Only donations that someone claimed for are here. All giving in New Zealand is
  more than this.
- **The latest year is not complete.** People have four years to claim, so the
  latest years rise with each release. Do not report a fall into the latest year
  as fewer people giving; the answer carries this warning.
- Payroll giving is separate: it is not in the other three commands.
- Until 2015 the figures come from a sample scaled up; from 2016 they count everyone.
- In 2009 the cap on claims went. Couples no longer split claims, so there were
  fewer, larger ones.
- Amounts are in millions of dollars (`NZD million`), except the average credit (`NZD`).

This is published statistics, not tax advice. To claim, send the user to
https://www.ird.govt.nz.

## Answers

JSON is `{meta, results}`. `meta` has the page and file address, the date the
file was last changed (`released`), the date Inland Revenue drew the data
(`extracted`), the end date of the data, the retrieval time (UTC), the licence
and `warnings`. `file_confirmed: false` with a warning means the page could not
be read and the known file was used. `partial: true` with `skipped` means odd
cells were left out. A year that is not published is an error (exit 2).

Each run makes two requests.

Credit Inland Revenue in writing (CC BY 4.0). Follow its
[attribution guidance for original and adapted statistics](https://www.ird.govt.nz/about-us/tax-statistics/licensing).
See
[references/source-notes.md](references/source-notes.md) for the source and its
limits. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.
