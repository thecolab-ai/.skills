---
name: nz-new-mortgage-rates
description: "Look up New Zealand monthly interest rates on actual new residential mortgage lending from RBNZ B30. Floating and fixed terms from six months to two years. National survey averages since April 2021, no advertised offers, bank quotes or advice."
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
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/new-residential-mortgage-weighted-average-interest-rates"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Rates on new residential mortgage lending

Read the [Reserve Bank B30 monthly series](https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/new-residential-mortgage-weighted-average-interest-rates).
Use rbnz-data for general dataset discovery or advertised retail rate charts.

```bash
python3 skills/nz-new-mortgage-rates/scripts/cli.py
python3 skills/nz-new-mortgage-rates/scripts/cli.py --month 2021-04 --json
```

- Omit `--month` for the latest survey month or use YYYY-MM since April 2021.
  Report that month separately from the publication date (`latest_data`,
  New Zealand time) and UTC retrieval time. Include the workbook link.
- The five rates in percent cover floating and four fixed terms. Each
  surveyed bank weights its rates by the value of new loans. The Reserve
  Bank then takes a simple average across banks. These figures describe
  new lending drawn down or facilities loaded during that month.
- Changes to existing loan structure are excluded. Never use as a current
  offer, individual rate or recommendation. Figures may be revised.
  One download includes all terms, with no paging.
  See [source notes](references/source-notes.md).

Report the stale warning for releases over 45 days old.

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

Missing or invalid observations are null. Report `meta.partial`, `missing_count`
and `missing_series` when affected. A selection without readable figures fails.
