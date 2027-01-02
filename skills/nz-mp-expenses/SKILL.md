---
name: nz-mp-expenses
description: "Look up what a New Zealand MP spent on travel and accommodation each quarter, as published by Parliament: Wellington and other accommodation, domestic and international travel, VIP transport, and inter-parliamentary travel. Use for 'how much did my MP spend on flights last quarter', MPs' expenses by member or party, and the published grand totals from July 2014 on. Does not cover ministers' travel (released by Internal Affairs), MP salaries or allowances, or single trips and receipts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "New Zealand Parliament"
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
  thecolab.source_url: "https://www.parliament.nz/en/mps-and-electorates/mps-expenses/"
  thecolab.allowed_domains: "www.parliament.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# MPs' travel and accommodation expenses

Parliament publishes one workbook for each quarter, about two months after it ends.
`scripts/cli.py` finds it in the [index](https://www.parliament.nz/en/mps-and-electorates/mps-expenses/)
and returns the printed amounts. It adds nothing up.

```sh
python3 skills/nz-mp-expenses/scripts/cli.py member Swarbrick --json
python3 skills/nz-mp-expenses/scripts/cli.py member "Judith Collins" --quarter 2016-03
python3 skills/nz-mp-expenses/scripts/cli.py party --json
python3 skills/nz-mp-expenses/scripts/cli.py party Labour --members --json
python3 skills/nz-mp-expenses/scripts/cli.py totals
python3 skills/nz-mp-expenses/scripts/cli.py quarters
```

- `--quarter` is the month the quarter ends (03, 06, 09 or 12). Without it the newest published
  quarter is used. State `period_start` and `period_end` with every amount.
- `member` matches the start of each word in the name, with or without macrons. It searches one
  quarter only. No match is an empty answer: the person was not listed in that quarter.
- To find who an electorate's MP is, use `nz-mps-electorates` first. The workbook has no electorates.

## Reading the amounts

- NZD, without GST and fringe benefit tax, as paid in the quarter. A negative amount is a credit,
  and `notes` carries the workbook's own explanation of late or credited costs.
- `parliamentary_service_total` is the printed "Grand Total". `inter_parliamentary_clerk` is paid by
  the Office of the Clerk and is **not** part of that total.
- `null` is a printed dash or a blank cell. **Ministers show dashes** because Ministerial Services
  pays for them. Say so instead of "spent nothing", and point to
  [Internal Affairs](https://www.dia.govt.nz/ministers_expenses).
- Up to the quarter ending 2024-12 travel is split into air and surface, and from 2025-03 into
  international and domestic. `columns` says which applies. The two splits cannot be compared.
- Independents have no printed party total, so `party` does not offer them. Use `member`.
- If `partial` is true, `skipped` names the rows that could not be read.
- Amounts are readable from the quarter ending 2014-09. Earlier ones are `.xls` or PDF files, whose
  links are given in the error. Single trips, receipts and reasons for travel are not published here.

Terms: [CC BY 4.0](https://www.parliament.nz/Copyright). Credit the Office of the Clerk/Parliamentary Service, link to the
[licence](https://creativecommons.org/licenses/by/4.0/) and indicate changes. Details of the layouts are in [source notes](references/source-notes.md).
Checks: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (live).
