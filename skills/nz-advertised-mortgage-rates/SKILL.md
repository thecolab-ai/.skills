---
name: nz-advertised-mortgage-rates
description: "Look up New Zealand banks’ average advertised standard and special first mortgage rates by term and month, including floating standard rates and conditional discounts (RBNZ B20 and B21). Excludes individual banks, negotiated loan rates and eligibility checks."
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
  thecolab.source_url: "https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/new-residential-mortgage-special-interest-rates"
  thecolab.allowed_domains: "www.rbnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Advertised mortgage rates in New Zealand

Get a month-end snapshot of first mortgage rates advertised to new
residential borrowers. Use the latest published month by default or
supply `--month YYYY-MM`. Each command reads one Reserve Bank workbook.

```bash
python3 scripts/cli.py standard
python3 scripts/cli.py special --month 2026-11 --json
python3 scripts/cli.py standard --month 2004-12
```

- [B20 standard](https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/%20new-residential-mortgage-standard-interest-rates) starts in December 2004 and excludes conditional discounts. It includes floating rates. Some historic terms have gaps.
- [B21 special](https://www.rbnz.govt.nz/statistics/series/exchange-and-interest-rates/new-residential-mortgage-special-interest-rates) starts in January 2017. Banks set eligibility conditions. This table covers fixed terms only.

Quote the term, month, product and simple average in percent per annum.
For floating rates, B20 uses a simple average and B3 uses a weighted
average of the same source rates. The figures can differ.
Compare only matching terms and months. These are advertised averages.
Individual rates, offers today and actual contracted prices are unknown.
A null rate means unpublished for the period. If partial, report skipped
series and reasons.

Cite the workbook, NZ publication date (`meta.latest_data`) and UTC
retrieval time separately. Figures can be revised. See
[source notes](references/source-notes.md) for checks and limits.

Credit © Reserve Bank of New Zealand as source and copyright owner.
The [terms of use](https://www.rbnz.govt.nz/about-our-site/terms-of-use)
require accurate, non-misleading reuse. Obtain permission from the rights
holder for third-party material. Keep automated access within 120 requests
per hour across the site and respect lower temporary limits. Avoid
excessive requests before scheduled releases and any disruption to the
site. The CLI supplies the prescribed User-Agent
`RBNZ-Automated-Agent/TheColab/nz-advertised-mortgage-rates`.
Public search engines must follow robots.txt.

[RBNZ robots.txt](https://www.rbnz.govt.nz/robots.txt) disallows all paths
(`Disallow: /`) for named AI agents including Claude-User, ChatGPT-User,
Google-Agent and Perplexity-User, and training crawlers including GPTBot
and ClaudeBot. For `User-agent: *` it sets
`Content-Signal: search=yes,ai-train=no,use=reference`.
Check that your use is allowed.
