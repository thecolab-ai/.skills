---
name: nz-kiwisaver-suspensions
description: "Look up New Zealand KiwiSaver savings suspension counts by month, ordinary or financial hardship type and duration in months. Inland Revenue statistics only. Excludes withdrawals and individual accounts."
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
  thecolab.source_url: "https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/contributions/savings-suspensions"
  thecolab.allowed_domains: "www.ird.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# KiwiSaver savings suspensions

Read [Inland Revenue's monthly statistics](https://www.ird.govt.nz/about-us/tax-statistics/kiwisaver/contributions/savings-suspensions).
Run from this directory. The default is the latest published month.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --month 2026-06 --json
```

- Use `--month YYYY-MM` within IRD's rolling monthly window. Quote the
  selected NZ month (`meta.period`) and the number of members on a
  savings suspension. These counts do not measure new requests or dollars.
- The two breakdowns cover the **same members**. Report ordinary and
  financial hardship under `type`. For `duration`, numeric labels indicate
  the suspension length in months. Each breakdown has its own published
  total (`is_total`). Never sum across breakdowns or months.
- Report returned and total row counts. If partial, identify the skipped
  rows and leave their counts unknown. Cite Inland Revenue, the workbook
  URL, its latest month (`meta.latest_data`) and UTC retrieval time.
  The workbook has no precise publication timestamp.

See [source notes](references/source-notes.md). Run `scripts/test_contract.py`
for offline checks or `scripts/smoke_test.py` for a live check with Python.

Fixtures and results adapt Inland Revenue material, © Crown copyright,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[IRD copyright conditions](https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright)
require accuracy and acknowledgement and prohibit derogatory or misleading use.
Branding, imagery and third-party material are excluded.
