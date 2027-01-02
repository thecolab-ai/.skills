---
name: nz-interest-only-mortgages
description: "Look up New Zealand interest-only and principal-and-interest residential mortgages, new lending by month and existing balances at quarter end, including high LVR shares and new interest-only commitments by borrower type. RBNZ C32 aggregates only, no individual loans, interest rates or repayment estimates."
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
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/new-and-existing-residential-mortgage-lending-by-payment-type"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Interest-only mortgages

Read the Reserve Bank's [C32 mortgage payment types](https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/new-and-existing-residential-mortgage-lending-by-payment-type).
Omit the month for the latest period available in that view.

```bash
python3 scripts/cli.py new
python3 scripts/cli.py existing --month 2026-09 --json
```

- `new` covers monthly registered bank commitments from July 2015.
  Amounts appear under both payment type and borrower type, with the
  same total repeated. The interest-only borrower breakdown excludes
  business purposes and includes first home buyers under owner occupiers.
- `existing` covers outstanding balances from September 2015. Only March,
  June, September and December are available. There is no borrower split.
- Quote the NZ period, measure and unit. Amounts are NZD millions.
  Percentages show the share above 80% loan-to-valuation ratio within
  each category. The Bank uses unrounded inputs and may revise data.
- Interest-only loans have no scheduled principal repayments and include
  fixed-limit revolving credit. A scheduled reducing limit falls under
  principal and interest. Keep commitments separate from balances.
- Preserve null values as unknown. Report `partial` and the affected
  labels. Cite the workbook URL, publication date (`meta.latest_data`,
  NZ calendar) and UTC retrieval timestamp.

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use) require accurate, non-misleading reuse and separate permission for third-party material. Keep automated RBNZ access within 120 requests per hour and observe any lower limits. The CLI supplies the required User-Agent.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.

See [source notes](references/source-notes.md) for workbook checks. Run `scripts/test_contract.py` with Python for offline tests or `scripts/smoke_test.py` for the fixtures and a live request.
