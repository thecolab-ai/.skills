---
name: nz-credit-card-balances
description: "Look up New Zealand credit card debt, seasonally adjusted balances, growth, overdue advances, limits, utilisation and interest rates by month from RBNZ C12. Distinguishes month-end business and personal balances from daily averages for personal cards. No individual accounts or bank offers."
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
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/credit-card-balances"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---
# NZ credit card balances

Read one of the [Reserve Bank's monthly C12 workbooks](https://www.rbnz.govt.nz/statistics/series/lending-and-monetary/credit-card-balances).
These are national credit and charge card figures. For dataset discovery use rbnz-data.

```bash
python3 skills/nz-credit-card-balances/scripts/cli.py
python3 skills/nz-credit-card-balances/scripts/cli.py --basis daily-average --json
python3 skills/nz-credit-card-balances/scripts/cli.py --all-measures --month 2023-12 --json
python3 skills/nz-credit-card-balances/scripts/cli.py --month 1981-01 --json
```

- Default `month-end` covers business and personal cards together from
  January 1981. The simple average standard rate applies only to personal
  classic cards. Credit limits cover cards available for spending.
- `daily-average` covers personal cards from July 2000. It distinguishes
  the weighted rate on interest-bearing advances from the effective rate
  across all personal advances, including interest-free balances.
- Use `--all-measures` with either basis for seasonally adjusted balances
  and their annual and monthly percentage changes (units marked `s.a.`).
  At month end this also returns the annual change in credit limits
  (`CRCD.MOA40.nay`, plain %). The default returns unadjusted measures.
- Use `--month YYYY-MM` or omit for the latest in that workbook. Always
  report the reference month and basis. The personal series can lag.
  Earlier months may have fewer measures. Null means unavailable, flagged
  by `partial`. Report `missing_count` and `missing_series`. Do not substitute
  zero or a different month.
- Balances and limits are NZD millions, rates percent per annum and
  utilisation percent. Values can be revised. Report the publication date
  (`latest_data`, NZ), workbook URL and UTC retrieval time. Totals count
  selected measures. No pagination. See [source notes](references/source-notes.md).

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use)
require accurate, non-misleading reuse. Third-party material needs
separate permission. Keep all automated RBNZ access within 120 requests
per hour and observe any lower limits. The CLI uses the required agent
format.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.

Missing or invalid observations are null and named in the notice. A selection without readable figures fails.
