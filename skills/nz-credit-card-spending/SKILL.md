---
name: nz-credit-card-spending
description: "Check monthly New Zealand credit and charge card spending from RBNZ C13. Compare cards used in NZ with NZ-issued cards used here or abroad, actual billings, seasonally adjusted totals and changes. Excludes debit cards, balances and individual accounts."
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
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/credit-card-spending"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Credit card spending

Read [Reserve Bank C13](https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/credit-card-spending)
monthly credit and charge card billings. These include cash advances and
exclude interest. Use nz-credit-card-balances for debt outstanding.

```bash
python3 skills/nz-credit-card-spending/scripts/cli.py
python3 skills/nz-credit-card-spending/scripts/cli.py --view issued --month 2026-11 --json
```

- Default `--view used` covers spending in New Zealand on domestic and
  overseas cards from December 1993.
- `--view issued` covers spending at home and abroad on NZ-issued cards
  from January 1981. Early months have totals only.
- Omit `--month YYYY-MM` for the latest in that workbook. State the view,
  month, release date (`meta.latest_data`, NZ), workbook URL and UTC
  retrieval time. The same domestic spending appears in both views.
- Actual and seasonally adjusted billings are NZD millions. Annual and
  monthly percentage changes use seasonally adjusted data. Use the
  published totals and changes. Rounding can affect comparisons.
- Preserve missing values as unknown (`null`, `partial` true), including
  gaps in adjusted cross-border data. Both workbooks leave those adjustments
  and their changes blank from March 2020 through November 2026.
  Quote the partial notice with `missing_count` and `missing_series`. Never
  derive a missing total from its components. The Bank can revise past months.

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use) require accurate, non-misleading reuse and separate permission for third-party material. Keep automated RBNZ access within 120 requests per hour and observe any lower limits. The CLI supplies the required User-Agent.

See [source notes](references/source-notes.md) for workbook checks. Run `scripts/test_contract.py` with Python for offline tests or `scripts/smoke_test.py` for the fixtures and a live request.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows sitewide
access for named AI agents including Claude-User, ChatGPT-User, Google-Agent
and Perplexity-User, and training crawlers including GPTBot. The general
rule sets `Content-Signal: search=yes,ai-train=no,use=reference`. Check
permission before use. Keep the CLI's identifying RBNZ-Automated-Agent
User-Agent and stay within 120 requests per hour or any lower limit.
