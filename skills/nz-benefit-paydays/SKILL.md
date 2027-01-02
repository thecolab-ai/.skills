---
name: nz-benefit-paydays
description: "When New Zealand benefits and pensions are paid: the next NZ Super (superannuation) and Veteran's Pension payment dates, the fortnightly payday calendar for a year, and the pay days Work and Income moves for public holidays such as Christmas, New Year, Easter, Anzac Day, King's Birthday and Labour weekend, with its office closures and early income declaration deadlines. Not for payment amounts or rates, someone's own weekly pay day or payment status, Working for Families or IRD payment dates, or StudyLink payments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "social-policy"
  thecolab.source_owner: "Work and Income, Ministry of Social Development"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.workandincome.govt.nz/eligibility/seniors/superannuation/payment-dates"
  thecolab.allowed_domains: "www.workandincome.govt.nz,map.workandincome.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ benefit paydays

Published payment dates from Work and Income, part of the Ministry of Social Development (MSD).

## Commands

```bash
python3 skills/nz-benefit-paydays/scripts/cli.py next --json
python3 skills/nz-benefit-paydays/scripts/cli.py next --payment veterans-pension --count 5 --json
python3 skills/nz-benefit-paydays/scripts/cli.py calendar --year 2027 --json
python3 skills/nz-benefit-paydays/scripts/cli.py changes --json
python3 skills/nz-benefit-paydays/scripts/cli.py changes --all --json
```

- `next` gives the next fortnightly paydays for `nz-super` (the default) or `veterans-pension`, from today in New Zealand.
- `calendar` gives every fortnightly payday in a year, 1998 to the last year published. For this year it reads each holiday
  notice, so it takes about 20 seconds.
- `changes` gives the holiday notices that still matter today, for all benefits. `--all` adds past notices, back to the
  oldest year in the news archive. Each has the pay days that move, the office closures and the deadlines for declaring income.

## Reading the answer

- `regular_payday` is the normal date. `published_new_payday` is the date Work and Income says it will pay instead, or
  `null` when no move was found in the sources read.
- If `meta.holiday_notices_checked` is false, describe the dates as unverified for holiday moves.
  When the notices are incomplete, `changes` returns the notices found with a warning or fails if none match.
- `null` does not promise that the date holds. A payday next to a public holiday is often moved, and the notice comes only
  weeks ahead. For a far-off date, say so.
- In `changes`, `moved` lists pay days for anyone normally paid on that day, weekly or fortnightly. `payment_dates_text` has
  the source's own words, including "No change" days and any limits such as closed childcare centres.
- NZ Super and Veteran's Pension are paid fortnightly on Tuesdays. Other benefits have a pay day that differs by person, so
  ask which day the person is normally paid. They can check in MyMSD.
- Banks process payments at different times.
- `meta.sources` lists every page used, with the date it was updated.

Do not work out dates beyond the published calendar, and do not promise a person's payment.

## Source and terms

Each answer has `meta.source_url` and the retrieval time in UTC and New Zealand time. MSD licenses the content under
[CC BY 4.0](https://www.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html): credit the
Ministry of Social Development. `meta.partial` is true when a notice or date could not be read, and `meta.skipped` names it.
Exit codes: `4` blocked, `5` source unavailable, `6` source changed. See `references/source-notes.md`. Check with
`scripts/smoke_test.py`.
