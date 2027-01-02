---
name: nz-court-reparations
description: "How much court-ordered reparation offenders still owe victims in New Zealand and how much was collected each year, plus the Collections Unit's total unpaid fines, new fines and receipts, for each year ended June since 2016. Use for questions such as how much reparation is unpaid, how much was paid last year, or how big the court fines debt is. National totals only: not one person's fine, reparation or payment, how to pay or enforce an order, ACC, or sentencing."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Ministry of Justice, via Figure.NZ"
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
  thecolab.source_url: "https://figure.nz/table/uqFp2mNxDIk8sPAs"
  thecolab.allowed_domains: "figure.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ court reparations

National amounts of reparation and court fines owed and collected, from the
Ministry of Justice Collections Unit's yearly table. Python standard library
only; no key.

```bash
python3 skills/nz-court-reparations/scripts/cli.py reparation --json
python3 skills/nz-court-reparations/scripts/cli.py reparation --from 2016 --json
python3 skills/nz-court-reparations/scripts/cli.py collections --json
python3 skills/nz-court-reparations/scripts/cli.py collections --year 2020/21 --json
```

- `reparation` gives the reparation still owed at the end of June and the
  reparation received during the year.
- `collections` gives the same for everything the Collections Unit handles
  (fines, fees and reparation): newly imposed, received, under arrangement, and
  the closing balance.
- A year is the year ended 30 June: 2025 is 2024/2025. Default is the latest; use
  `--year`, or `--from` and `--to`.

## Tell the user this

**The figures here can be a year behind.** On 30 December 2026 this source ended
at June 2025, while the Ministry had published figures to June 2026 on
15 September 2026. The Ministry's site does not allow automated collection, so
this skill does not read it. When `meta.warnings` says so, pass it on with the
Ministry's page: https://www.justice.govt.nz/justice-sector-policy/research-data/justice-statistics/data-tables/

## Read the figures correctly

- Amounts are whole New Zealand dollars and cents, not millions.
- `kind: balance` is owed on one day (`as_at`). `kind: during the year` is money
  over twelve months. Do not subtract one from the other.
- The amounts do not add up to the closing balance, and the Ministry says so: the
  balance also holds pending arrangements, appeals, reviews and fines under enforcement.
- Reparation is part of the collections figures, not on top of them.
- Received means received by the Collections Unit, not yet paid to a victim.
- This is money, not people or cases. It does not say how much of one year's
  orders was paid.
- Figure.NZ's own page dates these to December. That is wrong: the Ministry's
  workbook says 30 June, and the skill uses the workbook.

## Answers

JSON is `{meta, results}`. `meta` has the table's address, the workbook address,
the release date, the end date of the data, the retrieval time (UTC), the
licence, and `warnings`. `edition_confirmed: false` with a warning means the
search on Figure.NZ could not settle which edition is newest. `partial: true`
with `skipped` means odd cells were left out. A year that is not published is an
error (exit 2).

Each run makes two requests, five seconds apart (the site's crawl delay).

Credit "Ministry of Justice, via Figure.NZ" (CC BY 4.0). See
[references/source-notes.md](references/source-notes.md) for the source and its
limits. Tests: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py`.
