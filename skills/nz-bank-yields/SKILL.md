---
name: nz-bank-yields
description: "Look up New Zealand registered banks’ monthly yields on outstanding fixed and floating mortgage loans and business lending, or interest costs on savings and term deposits, from RBNZ B6 and B7 since 2017. Excludes offers and individual banks."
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
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/yields-on-loans"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ bank loan yields and deposit costs

Read the Reserve Bank's monthly weighted average yields and interest costs
on outstanding balances at registered banks. Run from this skill directory.

```bash
python3 scripts/cli.py loans
python3 scripts/cli.py deposits --month 2026-10 --json
python3 scripts/cli.py loans --month 2017-01 --json
```

- [B6 loans](https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/yields-on-loans)
  covers interest earned on loans fully secured on residential property
  (total, floating and fixed) and on business loans outside that category.
- [B7 deposits](https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/costs-of-deposits)
  covers interest expenses on total deposits, savings (call) accounts
  and term deposits.
- Use `--month YYYY-MM` from January 2017. Omit for the latest reporting
  month. Quote the selected month (`meta.month`), table, label and rate
  in **percent per annum**. RBNZ annualises monthly interest relative to
  average balances. These figures do not give current offers, the rate on
  a particular loan or a bank's profit margin.
- Report returned and total row counts. If partial, name skipped series and
  leave their rates unknown. Cite RBNZ, the workbook link, its publication
  date (`meta.latest_data`, NZ time) and UTC retrieval time. Figures can
  be revised. See [source notes](references/source-notes.md).

Credit © Reserve Bank of New Zealand as source and copyright owner.
The [terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use)
require accurate, non-misleading reuse. Obtain permission from the rights
holder for third-party material. Keep automated access within 120 requests
per hour across the site and respect lower temporary limits. Avoid
excessive requests before scheduled releases and any disruption to the
site. The CLI supplies the prescribed User-Agent
`RBNZ-Automated-Agent/TheColab/nz-bank-yields`.
Public search engines must follow robots.txt. RBNZ robots.txt disallows all paths for named AI agents including Claude-User, ChatGPT-User, Google-Agent and Perplexity-User and training crawlers including GPTBot and ClaudeBot, and sets `Content-Signal: search=yes,ai-train=no,use=reference` for `User-agent: *`. Check that your use is allowed.
