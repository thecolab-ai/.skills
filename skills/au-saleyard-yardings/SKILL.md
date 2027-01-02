---
name: au-saleyard-yardings
description: "Find Australian NLRS cattle, sheep or lamb yardings by date, sale type and saleyard over seven days. Returns reported head counts only, excluding price indicators, sale prices and forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Meat & Livestock Australia Limited"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://api-mlastatistics.mla.com.au/report/4"
  thecolab.allowed_domains: "api-mlastatistics.mla.com.au, www.mla.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian saleyard yardings

Read the National Livestock Reporting Service's [daily yardings report](https://www.mla.com.au/prices-markets/statistics/api/)
for cattle, sheep or lamb. Each lookup covers seven calendar days.

```bash
python3 scripts/cli.py cattle --end 2026-12-16 --saleyard Dalby
python3 scripts/cli.py lamb --end 2026-12-23 --json
```

- Choose one category. Sheep and lamb are separate. Omit `--saleyard` for
  all reported yards or use an exact [directory name or code](https://api-mlastatistics.mla.com.au/saleyard)
  ignoring case. The period ends yesterday AEST unless you set `--end`
  to a past date. MLA specifies midnight AEST (UTC+10) for daily updates.
- Report the date, sale type, category, yard, state and head count.
  Yardings count animals presented. Sales, prices and indicator sample
  sizes are outside this report. Distinguish an explicit zero from an
  unreported day or yard.
- Include both directory and report URLs, UTC retrieval time, latest
  matching date and any warning for observations over seven days old.
  State the returned count, source total before filtering, pages,
  skipped rows and directory issues. Flag partial results.
- A period with no rows in the verified report exits 0 with no results. Actual
  yardings stay unknown. Invalid input, or a yard missing from the directory or
  from a populated report, exits 2, access limits 4, network failures 5 and
  unverifiable or incomplete responses 6.

Reproduced courtesy of Meat & Livestock Australia Limited – www.mla.com.au

Retain that credit, copyright notices and the returned disclaimer.
The [MLA terms](https://www.mla.com.au/general/Terms-and-conditions/data-and-information/)
allow attributed use including commercial use. They prohibit misleading
use and resale for a fee where MLA data is the sole information supplied.
See [source notes](references/source-notes.md).
