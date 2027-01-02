---
name: nz-business-loans
description: "Look up New Zealand banks’ outstanding business loans by enterprise size, product or asset quality for a month. Covers SME growth, commercial property, interest-only and revolving credit balances, arrears and non-performing loans. Excludes agricultural lending, individual loan offers and interest rates."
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
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-assets-loans-by-business-size"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ business loans at month end

Read outstanding business loans at registered banks reported to the Reserve
Bank of New Zealand. Use the latest month by default or select a NZ month
with `--month YYYY-MM`. Run from this skill directory.

```bash
python3 scripts/cli.py size --group sme
python3 scripts/cli.py product --group commercial --month 2026-11 --json
python3 scripts/cli.py quality --group sme --json
```

Omit `--group` for the whole table. Each view accepts different groups.

| View | Groups | Coverage |
| --- | --- | --- |
| [size](https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-assets-loans-by-business-size) | total, sme, small, medium, large | S35 from December 2016. Business size uses turnover. The SME and large groups include annual growth adjusted for series breaks. |
| [product](https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-assets-business-loans-by-product) | total, commercial, sme-other, large-other | S36 from December 2016. The two other business groups exclude commercial property. |
| [quality](https://www.rbnz.govt.nz/statistics/series/registered-banks/business-loans-by-asset-quality) | total, sme, large | S51 from March 2018. Includes impaired loans, balances 90 days past due but unimpaired, non-performing loans, ratios and provisions. |

- Keep the group, measure, notes and unit. Balances are NZD millions.
  Percentages are growth in S35 and non-performing loan ratios in S51.
  No agricultural lending or individual bank quotes.
- RBNZ groups businesses by turnover. Small is below $1 million, medium
  is above $1 million and below $50 million, and large is above $50 million.
  The page leaves the exact thresholds unspecified. SME includes both small
  and medium enterprises.
- Totals overlap components. S51 coverage differs because the Bank does
  not collect detailed asset quality for business loans fully secured
  by residential property. Keep its totals separate. Check the source
  for series breaks, rounding and revisions, including the August 2026
  reclassification from housing into business loans.
- Report `partial` and name any `missing_series`. Null means unknown.
  Annual growth is blank for the first 12 months. Cite the table URL,
  month, NZ publication date (`meta.latest_data`) and UTC retrieval time.

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use) require accurate, non-misleading reuse and separate permission for third-party material. Keep automated RBNZ access within 120 requests per hour and observe any lower limits. The CLI supplies the required User-Agent.

See [source notes](references/source-notes.md) for workbook checks. Run `scripts/test_contract.py` with Python for offline tests or `scripts/smoke_test.py` for the fixtures and a live request.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows sitewide
access for named AI agents including Claude-User, ChatGPT-User, Google-Agent
and Perplexity-User, and training crawlers including GPTBot. The general
rule sets `Content-Signal: search=yes,ai-train=no,use=reference`. Check
permission before use. Keep the CLI's identifying RBNZ-Automated-Agent
User-Agent and stay within 120 requests per hour or any lower limit.
