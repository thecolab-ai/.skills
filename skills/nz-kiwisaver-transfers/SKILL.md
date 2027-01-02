---
name: nz-kiwisaver-transfers
description: "Look up how many times KiwiSaver members switched provider: transfers between scheme providers by month from July 2021 and by year ended 30 June from 2012, from Inland Revenue. National counts only. Does not say which providers gained or lost members, money moved, fund switches within one provider, withdrawals, fees, returns or how to switch."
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

# KiwiSaver transfers between providers

Reads the annual and monthly workbooks that Inland Revenue links from its
[KiwiSaver datasets page](https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/datasets).

Run from this directory:

```bash
python3 scripts/cli.py monthly
python3 scripts/cli.py monthly --month 2026-06
python3 scripts/cli.py monthly --from 2025-07 --json
python3 scripts/cli.py yearly
python3 scripts/cli.py yearly --from 2012 --json
```

## Reading the answer

- `monthly` gives the latest month, or a month or range from July 2021 as `YYYY-MM`.
- `yearly` gives years **ended 30 June**, from 2012, as printed. The current year has no total yet.
- These are **transfers, not people**: one member can move twice.
- December 2021 (211,568) and the June 2022 year (344,098) are far above the rest, because the outcomes
  of the default provider review took effect that month. Say so when they are in a comparison.
- `meta.files` lists both workbooks. Where they overlap and differ, the monthly one is used, with a warning.

## What to tell the person

- Give the period, the unit, "Inland Revenue" and the `source_url`, and say when it was retrieved.
- Pass on every entry in `meta.warnings`, such as a saved copy or old figures.
- If `meta.partial` is true, `partial_reasons` says what is missing. Say so.
- `value` null with `not_published` is unknown, not zero.
- The files do not say which providers people left or joined, or how much money moved.

## Source and terms

- Inland Revenue statistics, under
  [CC BY 4.0 New Zealand](https://www.ird.govt.nz/about-us/tax-statistics/licensing). When you republish
  them, say: "This work is based on Inland Revenue's Tax Statistics which are licensed by Inland Revenue
  for re-use under the Creative Commons Attribution 4.0 New Zealand Licence." Do not use its logo.
- Each workbook is downloaded once and kept for 24 hours.

See [source notes](references/source-notes.md). `scripts/test_contract.py` checks the
skill offline and `scripts/smoke_test.py` adds one live question.
