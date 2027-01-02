---
name: nz-mortgage-incomes
description: "Read New Zealand first home buyer and other owner occupier gross incomes by debt-to-income band and new mortgage amounts by borrower income band in RBNZ C41. No investor breakdown, individual borrower records, loan counts or eligibility decisions."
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
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/residential-mortgage-borrower-gross-income-bgi"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Mortgage borrower gross incomes

Look up [RBNZ C41](https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/residential-mortgage-borrower-gross-income-bgi)
for first home buyers and other owner occupiers. Run from this directory.

```bash
python3 scripts/cli.py --borrower first-home
python3 scripts/cli.py --borrower combined --month 2026-11 --json
```

- Omit filters for every group in the latest month. Use `--month YYYY-MM`
  from June 2017. Cite the observation month, NZ publication date
  (`meta.latest_data`), workbook link and UTC retrieval time.
- `first-home` and `other-owner` give gross income and average gross income
  by total debt-to-income ratio (TDTI), then new commitments by borrower
  gross income (BGI). Other owners exclude investment property collateral.
  BGI means the income banks accept for servicing after any discounts.
  `--borrower` also accepts `FHB`, `"first home buyers"` and
  `"other owner-occupiers"`. The same collateral exclusion applies.
- `combined` (also `"borrower without investment property collateral"`)
  includes both groups without investment property collateral.
  It gives new commitments by **both** BGI and TDTI. Follow the exact
  inequalities in each label. For example, $90,000 is in the lower band
  in E2 and starts the next band in G6–G10.
- Keep units with figures. Averages are NZD thousands. Gross income totals
  and monthly finalised loan commitments including increases are NZD millions.
  There are no investor series or loan counts here. Preserve nulls as unknown,
  flag partial data and list missing series. The bank may revise figures.

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use) require accurate, non-misleading reuse and separate permission for third-party material. Keep automated RBNZ access within 120 requests per hour and observe any lower limits. The CLI supplies the required User-Agent.

See [source notes](references/source-notes.md) for workbook checks. Run `scripts/test_contract.py` with Python for offline tests or `scripts/smoke_test.py` for the fixtures and a live request.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows sitewide
access for named AI agents including Claude-User, ChatGPT-User, Google-Agent
and Perplexity-User, and training crawlers including GPTBot. The general
rule sets `Content-Signal: search=yes,ai-train=no,use=reference`. Check
permission before use. Keep the CLI's identifying RBNZ-Automated-Agent
User-Agent and stay within 120 requests per hour or any lower limit.
