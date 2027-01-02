---
name: nz-pay-rules
description: "Look up New Zealand's official pay and tax rates with their start and end dates: minimum wage (now and back to 1997), income tax brackets, secondary tax codes, ACC earners' levy, KiwiSaver contribution rates, student loan threshold and interest, and IRD mileage rates per kilometre. Also public holidays and regional anniversary days, 2010 to next year. Use for \"what is the minimum wage\", \"tax brackets this year\", \"when is Auckland Anniversary\" or \"is 27 April a public holiday\". Gives rates and dates only: no take-home pay or holiday pay sums, and no advice. Not for benefit rates or Working for Families."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "jobs"
  thecolab.source_owner: "Employment New Zealand and Inland Revenue"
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
  thecolab.source_url: "https://www.employment.govt.nz/pay-and-hours/pay-and-wages/minimum-wage/minimum-wage-rates-and-types"
  thecolab.allowed_domains: "www.employment.govt.nz, www.ird.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ pay rules

Published rates and dates, read live from the official pages.

## Commands

```bash
python3 skills/nz-pay-rules/scripts/cli.py minimum-wage
python3 skills/nz-pay-rules/scripts/cli.py minimum-wage --date 2019-06-01 --json
python3 skills/nz-pay-rules/scripts/cli.py tax-brackets
python3 skills/nz-pay-rules/scripts/cli.py earners-levy --all --json
python3 skills/nz-pay-rules/scripts/cli.py kiwisaver
python3 skills/nz-pay-rules/scripts/cli.py student-loan
python3 skills/nz-pay-rules/scripts/cli.py vehicle-rates --year 2026
python3 skills/nz-pay-rules/scripts/cli.py public-holidays --year 2027 --region Auckland
python3 skills/nz-pay-rules/scripts/cli.py public-holidays --date 2026-04-27 --json
```

- Rate commands show the rate in force today (NZ time). `--date` picks another day; `--all` lists every period published.
- `vehicle-rates --year 2026` means the 2025-2026 income year. Without `--year` it finds the newest.
- `public-holidays` takes `--year` or `--date`, and `--region` for one province. All commands take `--json`.

## Answering

- **Give the dates with the rate:** `effective_from` and `effective_to`. An empty end date means the source gives none.
- **`status: not published` means the official page this skill read gives nothing for that date.** Say which page
  (`meta.source_url`) and repeat `note`; do not say that nobody has published it. `latest_published` is the last rate on
  that page, not a forecast. `not on this page` means the date is before, or in a gap in, what the source lists.
  `not found` means a finished year's page was not at the usual address, so the rate probably exists elsewhere.
- The student loan repayment threshold and the interest rate come from different pages and can cover different tax years.
  Check each one's `status`.
- A holiday with two `observed_dates` is on the first date for people who would normally work that day, and the second
  for everyone else.
- `source_error` means the official page contradicts itself, such as a wrong weekday. Tell the user.
- Provinces are the old provincial districts, not today's regions. Otago has no single agreed day.
- Repeat `meta.disclaimer` with regional dates: the source asks people to confirm them with the local council.
- Don't work out anyone's pay or tax from these figures, or advise on entitlements.

## Not covered

Benefits (`winz-rates-nz`), Working for Families (`ird-wff-rates-nz`), school terms (`school-terms-nz`), tax brackets
before 1 April 2024, employer ACC levies, and shop closing rules.

## Terms

- Inland Revenue: [CC BY 4.0](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright).
- Employment New Zealand (minimum wage and holidays):
  [Crown copyright](https://www.employment.govt.nz/employment-new-zealand/copyright). **Free for personal or
  non-commercial use** with attribution and any disclaimers. Check before commercial reuse.
- robots.txt allows these pages on both sites; Employment New Zealand asks for 5 seconds between requests. Each command
  reads one to five pages.

## Resources

- `scripts/cli.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` — pages, checks and traps
