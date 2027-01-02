---
name: nz-sector-lending
description: "Read New Zealand monthly credit balances and annual growth for housing, personal consumer debt, business and agriculture, including bank and non-bank lending splits where reported. RBNZ C5 aggregates only, no individual lender rates or credit decisions."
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
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/registered-banks-and-non-bank-lending-institutions-sector-lending"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Credit by sector and lender type

Read the Reserve Bank's [C5 sector lending](https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/registered-banks-and-non-bank-lending-institutions-sector-lending)
for New Zealand registered banks and non-bank lending institutions.

```bash
python3 scripts/cli.py --sector consumer
python3 scripts/cli.py --month 2021-02 --json
```

- Omit filters for all sectors in the latest month. Choose `--sector`
  with `housing`, `consumer`, `combined`, `business` or `agriculture`.
  The headings `"Personal consumer"` and `"Housing & personal consumer"`
  also select `consumer` and `combined` respectively. When copying a page
  heading, use single quotes to preserve the dollar sign, as in
  `--sector 'Housing and personal consumer ($m)'`.
  Consumer lending includes credit cards, overdrafts and term loans
  without full residential property security. Housing includes owner
  occupiers and residential investors. Business excludes agriculture.
- `combined` covers housing and personal consumer debt together.
  Totals overlap lender components. Agriculture has only a sector total.
  Quote month-end balances in NZD millions. Annual percentage growth is
  the Bank's published sector figure adjusted for breaks in the series.
  Do not derive it from rounded balances or apply it to a lender subgroup.
- `--month YYYY-MM` starts December 1990 for combined and agriculture
  totals. Other balances start June 1998. Growth series start a year
  after the corresponding sector total. Preserve missing values as
  unknown. Report `partial` and the affected `missing_series`.
- Cite the month, series, source URL, NZ publication date
  (`meta.latest_data`) and UTC retrieval time. Data may be revised.

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use) require accurate, non-misleading reuse and separate permission for third-party material. Keep automated RBNZ access within 120 requests per hour and observe any lower limits. The CLI supplies the required User-Agent.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.

See [source notes](references/source-notes.md) for workbook checks. Run `scripts/test_contract.py` with Python for offline tests or `scripts/smoke_test.py` for the fixtures and a live request.
