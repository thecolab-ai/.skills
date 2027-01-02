---
name: nz-trust-income
description: "How many trusts and estates file tax returns in New Zealand, how much income they report (dividends, interest, business, residential rent, other), and how much is taxed as trustee income or passed to beneficiaries, for each tax year since 2001. Use for questions such as how much income trusts earn, how many returns showed nil income or a loss, or what share went to beneficiaries. National totals only. Not for one trust, its trustees or beneficiaries, how many trusts exist, the trustee tax rate, tax advice, or charities."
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
  thecolab.source_url: "https://www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/trusts-and-estates-statistics/income-of-trusts-and-estates-statistics-datasets"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ trust and estate income

Yearly national figures from the tax returns (IR6) of trusts and estates, from
Inland Revenue's statistics workbook. Python standard library only; no key.

```bash
python3 skills/nz-trust-income/scripts/cli.py returns --json
python3 skills/nz-trust-income/scripts/cli.py income --from 2020 --json
python3 skills/nz-trust-income/scripts/cli.py allocation --json
python3 skills/nz-trust-income/scripts/cli.py allocation --from 2016 --to 2025 --json
```

- `returns` gives the returns filed, and how many had a nil income or a loss, or a
  positive income.
- `income` gives total income and its sources: dividends, interest, business,
  residential rent (from 2020) and other.
- `allocation` gives the income passed to beneficiaries and the income kept as
  trustee income, in dollars and as a percentage.
- A year is the tax year ended 31 March: 2025 is April 2024 to March 2025. Default
  is the latest; use `--year`, or `--from` and `--to`.

## Read the figures correctly

- **Trusts and estates are counted together.** The source does not split them.
- A return is not a trust: many trusts have no income and need not file. This is not
  the number of trusts in New Zealand.
- Total income is after claimed losses and expenses. Amounts are `NZD million`.
- **2024 is not a normal year**: total income was several times that of the years
  around it, mostly from dividends. Inland Revenue says companies paid dividends to
  trusts before the 1 April 2024 rate rise to 39 percent for non-estate trusts with
  over $10,000 in trustee income. Income fell back in 2025. See
  https://www.ird.govt.nz/about-us/tax-statistics/revenue-refunds/trusts-and-estates-statistics/trusts-ir6.
  Show the years beside it before calling something a trend.
- From 2020 the separate rent line covers only residential properties subject to
  the residential property deduction rules. Before 2020 rent was in business
  income, so the two do not compare across 2020.
- Recent years are revised as returns come in; `meta.notes` says which of the years in
  the answer were revised.
- Trustee income is taxed at the trustee rate, beneficiary income at each person's
  own rate. This is published statistics, not tax advice.

## Answers

JSON is `{meta, results}`. `meta` has the page and file address, the date the
file was last changed (`released`), the end date of the data, the retrieval time
(UTC), the licence and `warnings`. A null `value` with a `note` was not published
for that year. `file_confirmed: false` with a warning means the page could not be
read and the known file was used. `partial: true` with `skipped` means odd cells
were left out. A year that is not published is an error (exit 2).

Each run makes two requests.

Credit Inland Revenue in writing (CC BY 4.0). Follow its
[attribution guidance for original and adapted statistics](https://www.ird.govt.nz/about-us/tax-statistics/licensing).
See
[references/source-notes.md](references/source-notes.md) for the source and its
limits. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.
