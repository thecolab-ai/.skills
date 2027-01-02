---
name: nz-average-deposit-rates
description: "Find New Zealand month-end average advertised savings rates, including or excluding bonus, cash PIE, term deposit and term PIE interest rates by term since 2017 (Reserve Bank B25–B27). No individual bank offers or tax calculations."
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
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/new-interest-bearing-term-deposit-interest-rate"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Average deposit rates in New Zealand

Read a single Reserve Bank monthly workbook per call. Omit `--month` for the
latest observation or pass YYYY-MM from January 2017. Add or remove `--json`
on any lookup.

```bash
python3 skills/nz-average-deposit-rates/scripts/cli.py savings
python3 skills/nz-average-deposit-rates/scripts/cli.py term --month 2026-11 --json
python3 skills/nz-average-deposit-rates/scripts/cli.py term-pie
```

- [B25 savings](https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/new-interest-bearing-call-savings-account-interest-rates) separates conditional accounts including and excluding bonus, unconditional accounts and on-call cash PIE. A bonus depends on the bank's conditions.
- [B26 term](https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/new-interest-bearing-term-deposit-interest-rate) covers term deposits with a minimum NZD 10,000 investment.
- [B27 term-pie](https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/new-interest-bearing-term-portfolio-investment-entity-deposit-interest-rates) covers fixed-term Portfolio Investment Entity accounts. Keep these separate from ordinary term deposits.

For July 2026 comparisons, RBNZ's 7 September 2026 B25 note records revisions to unconditional savings and cash PIE rates. Use the revised workbook figures.

Quote simple averages of new customer rates advertised at month end by registered banks with available offerings. Keep percentages per annum, product, category and observation month together. Use only matching months and terms for comparisons. Never infer an individual rate or after-tax return.

Include the workbook URL, publication date (`meta.latest_data`, New Zealand) and UTC retrieval timestamp separately. Figures can be revised. Report any skipped series in the partial-month notice. A missing rate is unknown. One download covers the full series. See [source notes](references/source-notes.md).

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use) require accurate, non-misleading reuse and separate permission for third-party material. Keep automated RBNZ access within 120 requests per hour and observe any lower limits. The CLI supplies the required User-Agent.

Run `scripts/test_contract.py` with Python for offline checks or `scripts/smoke_test.py` for fixtures and one live B26 request.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows sitewide
access for named AI agents including Claude-User, ChatGPT-User, Google-Agent
and Perplexity-User, and training crawlers including GPTBot. The general
rule sets `Content-Signal: search=yes,ai-train=no,use=reference`. Check
permission before use. Keep the CLI's identifying RBNZ-Automated-Agent
User-Agent and stay within 120 requests per hour or any lower limit.
