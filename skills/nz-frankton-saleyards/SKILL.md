---
name: nz-frankton-saleyards
description: "Read the latest or previous Frankton, Waikato combined livestock sale report from NZ Farmers Livestock. Look up sheep and pig per-head prices or cattle breed, average weight, per-kilo and per-head lines. No standalone weaner sales, live bids or market valuations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "hamilton"
  thecolab.category: "farming"
  thecolab.source_owner: "NZ Farmers Livestock"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://mylivestock.co.nz/go/report/marketReports"
  thecolab.allowed_domains: "admin.mylivestock.co.nz,mylivestock.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Frankton livestock sale prices

Look up the first combined Frankton sheep and cattle report in [NZ Farmers Livestock market reports](https://mylivestock.co.nz/go/report/marketReports). It may also include pigs. Standalone weaner reports and other yards are outside this lookup.

```bash
python3 scripts/cli.py --stock sheep
python3 scripts/cli.py --stock cattle --query "weaner bulls" --json
python3 scripts/cli.py --query "Angus weaner bulls" --json
python3 scripts/cli.py --previous --query "prime lambs" --json
```

Use `--previous` for the preceding combined sale. Omit stock and query filters for all lines on both pages. Stock choices are sheep, cattle and pigs. Search matches a substring or all supplied words across the breed and class in any order. Keep repeated breed names with their own class and sale date. Dates are NZ local and can differ between sheep and cattle. The later date describes the report.

Amounts are source strings, including ranges. Report the per-head price separately from cattle price per kilo and average weight. Dollars are assumed NZD, weights assumed kg, GST unknown. A null means that column is absent. Never pair range endpoints to reconstruct individual lots. No matching line leaves prices unknown.

Include the dated PDF link, publisher and UTC retrieval time. NZ Farmers Livestock disclaims accuracy and completeness. Report any `meta.skipped_count` and named `meta.skipped` lines. The parser flags reports over 28 days old and rejects unverified layouts.

© NZ Farmers Livestock. The [online terms, section 13](https://mylivestock.co.nz/docs/NZFLL-Terms-Conditions-Online.pdf) reserve intellectual property rights and grant no commercial use rights. Use as a personal reference. See [source notes](references/source-notes.md).

Both sites’ robots.txt files signal reference use, exclude AI training and disallow GPTBot and other named crawlers.
