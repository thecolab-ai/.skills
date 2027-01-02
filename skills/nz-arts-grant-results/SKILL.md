---
name: nz-arts-grant-results
description: "Look up New Zealand arts grant results by funding round at Creative New Zealand. Find historical round links, dates results were posted, grants awarded, eligible applications and total funding awarded or requested. Excludes funding deadlines, individual recipients and success forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Creative New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://creativenz.govt.nz/funding-and-support/results/funding-rounds"
  thecolab.allowed_domains: "creativenz.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Creative New Zealand grant results

Read published [funding round results](https://creativenz.govt.nz/funding-and-support/results/funding-rounds)
for a specific round. Use `nz-arts-funding` for application dates.
Run from this skill directory.

```bash
python3 scripts/cli.py --find "creative impact 2026" --json
python3 scripts/cli.py --find "Ngā Toi Māori 2025" --json
python3 scripts/cli.py --round creative-impact-fund-2026---round-2
python3 scripts/cli.py --round international-arts-impact-fund-2026 --json
```

- `--find` matches all given words in any order in the URL identifier.
  Macrons, quotes and dash styles are optional. Try `2021/22` or
  `2021–22` for split years. This searches only
  [sitemap](https://creativenz.govt.nz/sitemap.xml) entries, with unknown
  historical coverage. `total` includes skipped entries, `returned`
  counts matches. Report `skipped_count` and the round identifiers or
  positions in `skipped`. `page_modified` comes from lastmod and `latest_data`
  is the latest such date among matches. Use these only as page dates.
- Copy a returned `round` exactly, including repeated hyphens. With
  `--round`, `latest_data` is the published Results posted date.
  Report the exact title, date, grant count, total awarded, eligible
  applications and total requested. Rates and recipient lists are
  outside scope. Dollar amounts retain the printed $ sign. The boxes
  give no currency code. Totals can cover several years. An offer
  does not establish payment or annual expenditure.
- Each command reads one unpaged source. Give the source link and UTC
  retrieval time. Source dates are calendar days without time zones.
  Missing optional figures are unknown (`null`) and set `partial`.
  Do not assume the sitemap lists every award or that pages are current.
- Exit 2 means invalid input or no match, 4 blocked, 5 unavailable and
  6 missing or changed structure or an unverified miss with skipped entries.
  The New Leaders Programme 2026 publishes `participants_selected`,
  `cohort_year` and eligible applications. Keep selections separate from
  grants. Other pages with narrative text only may require direct reading.

The footer states Copyright Creative NZ 2021. Its
[general copyright statement](https://creativenz.govt.nz/copyright)
returned a page-not-found notice at verification. No open licence or
commercial reuse permission was found. Check rights before redistribution.
See [source notes](references/source-notes.md).
