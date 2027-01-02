---
name: au-company-insolvencies
description: "Check monthly counts of Australian companies first entering external administration or controller appointments, by industry and principal place of business. Uses ASIC Series 1. No company names, individual cases or legal advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Securities and Investments Commission"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.asic.gov.au/about-asic/corporate-publications/statistics/insolvency-statistics"
  thecolab.allowed_domains: "www.asic.gov.au,download.asic.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian company insolvency statistics

Use [ASIC Series 1](https://www.asic.gov.au/about-asic/corporate-publications/statistics/insolvency-statistics), table 1.4.2, for monthly counts of companies first entering external administration or having a controller appointed. Requires Python 3.10+ and the standard library. Each call downloads the current weekly Excel file (about 18 MB).

```bash
python3 skills/au-company-insolvencies/scripts/cli.py --industry Construction
python3 skills/au-company-insolvencies/scripts/cli.py --month 2026-11 --state VIC --industry Construction --json
python3 skills/au-company-insolvencies/scripts/cli.py --month 2026-11 --json
```

- Defaults to the latest reported month and national total (AU). Use a calendar month from July 2021 and a state or territory name or abbreviation. The location is the principal place of business. Omit the industry to see all 20 division headings including Unknown. Use a full or short workbook heading. Matching ignores case, accents, quotes and commas, and treats dashes as spaces and `&` as “and”.
- Cite the workbook, sheet row, month, release date, data cut-off (`latest_data`), UTC retrieval time and `partial_month`. The cut-off is an Australian calendar date. A partial month ends at the cut-off. The weekly publication typically lags by two weeks.
- Give the count for the selected division separately from `all_industries_companies`. Each company counts individually. ASIC flags 542 related companies affecting August 2026, especially NSW and construction. See the workbook Contents notes before comparing months.
- Report `meta.provisional` separately from month coverage. True means ASIC shaded the figures blue, false means no shading, and null means unknown. A complete month can still be provisional. ASIC stops revising figures after the preliminary period. See [ASIC's interpretation guide](https://www.asic.gov.au/about-asic/corporate-publications/statistics/insolvency-statistics/how-to-interpret-asics-corporate-insolvency-statistics). No Series 2 counts, company search or insolvency determination.
- All matches arrive together. Report any `skipped_count` and `skipped` entries from the selected month. A missing count or total is unknown. A missing state row means the count is unknown. Invalid or absent selections exit 2, access restrictions 4, network failures 5 and unverifiable releases 6.

© Australian Securities & Investments Commission. [ASIC's copyright terms](https://www.asic.gov.au/about-asic/dealing-with-asic/copyright-and-linking-to-our-websites/) allow verbatim reproduction of ten specified document classes with attribution under CC BY 4.0 and require permission for other content. No open licence assumed for the workbook. Check permission before reproduction or commercial reuse. Credit ASIC and avoid implying endorsement. See [source notes](references/source-notes.md).
