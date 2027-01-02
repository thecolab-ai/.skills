---
name: nz-kiwisaver-contributions
description: "Read New Zealand KiwiSaver transfers from Inland Revenue to scheme providers by month or June year. Employee deductions, employer and voluntary contributions, Crown payments and totals in NZD millions. No direct provider contributions, individual accounts or entitlement calculations."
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
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/contributions/scheme-providers-payments"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# KiwiSaver payments to scheme providers

Read [Inland Revenue's contribution statistics](https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/contributions/scheme-providers-payments).
Run from this directory. The default is the latest month.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --month 2026-07 --json
python3 scripts/cli.py --year 2026 --json
```

- Use `--month YYYY-MM` in the rolling monthly window or `--year YYYY`
  for a year ended 30 June from 2008. Use `--year latest` for the latest
  June year. Quote the period, **NZD millions**, category and workbook URL.
- These are gross payments through IRD. They exclude refunds, contributions
  IRD still holds, voluntary payments made directly to providers and
  government contributions to complying funds. They do not measure fund returns.
- Use the published totals. Subtotals overlap the individual categories.
  Rounding can affect the sum. The annual series includes historical
  fee subsidies and kick-start payments. Keep reported zeroes distinct
  from any `skipped` categories and flag `partial` results.
- Give the latest period available (`meta.latest_data`), annual figures'
  reference month where supplied, and UTC retrieval time. The workbooks
  give no precise publication timestamp.

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
with Python for offline checks or `scripts/smoke_test.py` for a live request.

Fixtures and results adapt Inland Revenue material, © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[IRD copyright conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
require accuracy and acknowledgement and prohibit derogatory or misleading use.
Branding, imagery and third-party material are excluded.
