---
name: nz-bank-profits
description: "Check quarterly bank profits before and after tax, net interest margin, income, expenses, assets and returns for New Zealand registered banks in RBNZ S20. National aggregates since 1991. No individual bank results or forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Reserve Bank of New Zealand"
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
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-summary-income-statement-and-related-ratios"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ registered bank profits

Read the [S20 summary income statement and related ratios](https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-summary-income-statement-and-related-ratios) from the Reserve Bank of New Zealand.

```bash
python3 skills/nz-bank-profits/scripts/cli.py
python3 skills/nz-bank-profits/scripts/cli.py --quarter 1992-Q4 --group income --json
```

Omit `--quarter` for the latest calendar quarter or use YYYY-Q1 through
YYYY-Q4 from 1991-Q2. Omit `--group` for all measures or choose `income`,
`balance`, `returns`, `margin`, `other` (other ratios) or `banks` (bank count).
S20 section names such as `--group "Profit ratios"` also work, with or
without the table's matching `(%)` or `($m)` suffix. The count
is registered banks. S20 gives no separate survey response count.

Report the quarter, series, unit, workbook URL, publication date
(`meta.latest_data`, NZ) and UTC retrieval timestamp.

- Amounts are NZD millions. Income and expenses are quarterly flows.
  Preserve negative values and published totals. Rounding can affect sums.
- Keep the annualised percentage label where present. Return on equity
  covers banks incorporated in New Zealand only. Net interest margin
  uses average interest-earning assets as its denominator.
- Figures can be revised. Accounting standards changed during 2005–2007.
  The Bank also changed data sources in 2013. Use caution comparing periods.
  These data do not establish an individual bank's performance.

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use) require accurate, non-misleading reuse and separate permission for third-party material. Keep automated RBNZ access within 120 requests per hour and observe any lower limits. The CLI supplies the required User-Agent.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.

See [source notes](references/source-notes.md) for workbook checks. Run `scripts/test_contract.py` with Python for offline tests or `scripts/smoke_test.py` for the fixtures and a live request.

Missing or invalid observations are null and named in the notice. A selection without readable figures fails.
