---
name: nz-kiwisaver-withdrawals
description: "Check how much New Zealand KiwiSaver members withdrew for first homes and financial hardship and how many members IRD recorded by month or June year. National figures only. No eligibility decisions or retirement withdrawals."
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
  thecolab.source_url: "https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/datasets"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# KiwiSaver first home and hardship withdrawals

Read national figures from [Inland Revenue](https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/datasets).

```bash
python3 skills/nz-kiwisaver-withdrawals/scripts/cli.py
python3 skills/nz-kiwisaver-withdrawals/scripts/cli.py --month 2025-11 --json
python3 skills/nz-kiwisaver-withdrawals/scripts/cli.py --year 2026 --json
```

- Default is the latest month. Choose a month from August 2016 or a year
  ending 30 June from 2012. Use `--year latest` for the latest June year.
- Report the period and unit together. Monthly amounts are **NZD millions**.
  Annual amounts are **NZD rounded to $100**. Amounts are decimal strings.
  Use the published total, as rounding can affect the sum.
- Counts are distinct members rounded to tens. People can withdraw in both
  categories or several months. Never sum counts. IRD omits the combined
  annual member count, returned as null with `partial` true.
- Scheme providers may report incomplete data. Monthly snapshots exclude
  later reversals and late approvals. Retirement withdrawals are outside
  coverage. Leave personal eligibility and advice to the scheme provider.
- Cite the workbook URL, reference period in NZ time, latest available
  period (`meta.latest_data`) and UTC retrieval time. No publication
  timestamp is assumed.

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
with Python for offline checks or `scripts/smoke_test.py` for a live request.

Fixtures and results adapt Inland Revenue material, © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[IRD copyright conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
require accuracy and acknowledgement and prohibit derogatory or misleading use.
Branding, imagery and third-party material are excluded.
