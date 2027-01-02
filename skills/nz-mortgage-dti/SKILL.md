---
name: nz-mortgage-dti
description: "Read New Zealand monthly residential mortgage commitments by debt-to-income (DTI) band for first home buyers, other owner-occupiers and investors, including Auckland and selected high LVR breakdowns. RBNZ C40 amounts and loan counts, no personal DTI calculation or lending decision."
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
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/residential-mortgage-lending-by-debt-to-income-dti-purpose-use"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Mortgage debt-to-income bands

Look up [RBNZ C40](https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/residential-mortgage-lending-by-debt-to-income-dti-purpose-use).
Defaults to all national series for the latest month.

```bash
python3 scripts/cli.py --borrower first-home
python3 scripts/cli.py --area auckland --borrower investors --month 2026-11 --json
```

- `--area nz` includes Auckland. `auckland` covers loans secured by any
  Auckland investment property or an Auckland owner-occupied property,
  except when all investment collateral on that loan is outside Auckland.
  There is no separate Auckland total. `Tāmaki Makaurau` selects Auckland.
- `--borrower` accepts `total`, `first-home`, `other-owner` (without
  investment property collateral), `owner-with-investment` (with it)
  or `investors`. Omit to see every group in the selected area. You can
  also use `FHB`, `"first home buyers"`, `investor` or the full other
  owner-occupier label specifying with or without investment property collateral.
- Quote the band boundaries and units. Monthly finalised mortgage offers
  including increases are in NZD millions. Borrower numbers count committed
  loans. TDTI relates total debt to gross income accepted for servicing.
  LVR means loan-to-valuation ratio. The LVR above 80% breakdown overlaps
  other bands and covers amounts only for national `first-home` and `other-owner`.
- `--month YYYY-MM` starts June 2017. Many series, including investors
  and owners with investment collateral, begin October 2018. Preserve
  nulls as unknown and report `partial` with `missing_series`. An explicit
  Unknown DTI band measures loans for which the bank lacks a reliable DTI.
- Cite the month, publication date (`meta.latest_data`, NZ calendar),
  workbook URL and UTC retrieval time. Figures may be revised.

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use) require accurate, non-misleading reuse and separate permission for third-party material. Keep automated RBNZ access within 120 requests per hour and observe any lower limits. The CLI supplies the required User-Agent.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.

See [source notes](references/source-notes.md) for workbook checks. Run `scripts/test_contract.py` with Python for offline tests or `scripts/smoke_test.py` for the fixtures and a live request.
