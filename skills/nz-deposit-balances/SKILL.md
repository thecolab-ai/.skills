---
name: nz-deposit-balances
description: "Look up New Zealand bank account counts and total NZD balances by deposit size, month and sector for savings, transaction and term deposit accounts in RBNZ S45 and S46. Excludes nil balances, foreign currency, rates and individual customer data."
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
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-liabilities-deposits-by-size-value"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ bank deposits by balance band

Read registered bank deposits at month end from RBNZ. Select
[value in NZD millions](https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-liabilities-deposits-by-size-value)
or [number of accounts](https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-liabilities-deposits-by-size-number).

```bash
python3 scripts/cli.py value --type savings --sector household
python3 scripts/cli.py accounts --type term --sector other --month 2026-11 --json
```

- Omit filters for the full latest month. Choose `--month YYYY-MM` from
  December 2017 and `--type transaction`, `savings` or `term`.
- `--sector household` includes resident and non-resident households.
  `other` includes businesses, government and financial institutions.
  `combined` gives each product's overall total only.
- Each band describes the NZD balance of one account. Counts can include
  several accounts per customer. Nil balances and foreign currency are
  excluded. Keep the printed ranges, including the wider first term
  deposit band. Totals overlap their components. Rounding and revisions
  can affect comparisons. See the Bank's September 2026 reclassification
  note before comparing across sectors or time.
- Quote the NZ month, group, band and unit. Compare only matching months,
  bands and groups. Report any `partial` result and `missing_series`.
  Preserve null values as unknown. Cite the source URL, NZ publication
  date (`meta.latest_data`) and UTC retrieval timestamp.

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use) require accurate, non-misleading reuse and separate permission for third-party material. Keep automated RBNZ access within 120 requests per hour and observe any lower limits. The CLI supplies the required User-Agent.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.

See [source notes](references/source-notes.md) for workbook checks. Run `scripts/test_contract.py` with Python for offline tests or `scripts/smoke_test.py` for the fixtures and a live request.
