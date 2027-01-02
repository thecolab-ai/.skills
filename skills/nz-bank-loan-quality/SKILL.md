---
name: nz-bank-loan-quality
description: "Read Reserve Bank of New Zealand S50 bank loan balances by purpose, impaired loans, 90 days past due but not impaired, non-performing ratios and provisions for the seven published summary months. No borrower counts or forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Reserve Bank of New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "1h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-assets-loans-by-asset-quality"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bank loan quality by purpose

Read the [S50 summary](https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-assets-loans-by-asset-quality).
Use rbnz-data for workbook discovery and longer histories.

```bash
python3 scripts/cli.py --purpose housing
python3 scripts/cli.py --purpose consumer --history --json
python3 scripts/cli.py --json
```

- Default to the latest observation across all purposes. Use `--history`
  for five recent months plus the same month one and two years earlier.
  These are snapshots. Keep the observation month, NZ release date
  (`latest_data`), source URL and UTC retrieval time separate.
- `--purpose` accepts total, housing, consumer, business, commercial-property,
  other-business, agriculture, dairy, other-agriculture or other. S50 labels
  such as `--purpose "Personal consumer loans"` also work, with or without
  the table's `($m)` suffix. Housing
  covers owner occupier and residential investor use. Consumer includes
  credit cards, overdrafts and term loans without full residential security.
  Some groups include other rows. Never add all categories together.
- Report NZD millions and the published ratio in percent. Non-performing
  loans include impaired loans and those 90 days past due but unimpaired.
  These are rounded balances. Zero can reflect rounding. Preserve revised
  or new flags and unavailable reasons, including two omitted measures
  under All other loans. Avoid inferring borrower counts or individual risk.
  See [source notes](references/source-notes.md).
- Report `meta.skipped_count` and the affected purpose, month and measure in
  `meta.skipped` for invalid figures. Source omissions remain in `unavailable`.
- When comparing housing and business across August 2026, flag the S50
  note dated 30 September 2026. One bank reclassified about NZD 122.5 million
  from housing to business. S50 also differs from S31 in how it covers
  business lending fully secured by residential property.

Credit © Reserve Bank of New Zealand as source and copyright owner.
[Terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use)
require accurate, non-misleading reuse. Third-party material needs
separate permission. Keep all automated RBNZ access within 120 requests
per hour and observe any lower limits. The CLI uses the required agent
format. RBNZ robots.txt disallows all paths for named AI agents including Claude-User, ChatGPT-User, Google-Agent and Perplexity-User and training crawlers including GPTBot and ClaudeBot, and sets `Content-Signal: search=yes,ai-train=no,use=reference` for `User-agent: *`.
Check that your use is allowed.
