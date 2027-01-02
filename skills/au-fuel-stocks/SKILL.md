---
name: au-fuel-stocks
description: "Look up Australian month-end petroleum stocks in megalitres and published days of consumption cover for petrol, diesel, jet fuel and other products by month. National figures only. Excludes real-time supplies, station stock and IEA import cover."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Australian Government Department of Climate Change, Energy, the Environment and Water"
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
  thecolab.source_url: "https://data.gov.au/data/dataset/australian-petroleum-statistics"
  thecolab.allowed_domains: "data.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian fuel stocks and consumption cover

Read the current [Australian Petroleum Statistics workbook](https://data.gov.au/data/dataset/australian-petroleum-statistics).
Use Python 3.10+ from the repository root.

```bash
python3 skills/au-fuel-stocks/scripts/cli.py
python3 skills/au-fuel-stocks/scripts/cli.py --product diesel --month 2026-09 --json
```

- Defaults to all nine product groups in the latest published month.
  Use `--month YYYY-MM` and optionally `--product` with `petrol`, `diesel`,
  `jet`, `avgas`, `lpg`, `crude`, `fuel-oil`, `lubricants` or `other`.
  Preserve the source product name.
- Report the month, national end-of-month stocks in megalitres (ML) and
  published days of consumption cover. Cover assumes recent consumption
  continues with no production, imports or exports. It cannot predict
  a run-out date. Avoid adding days across products.
- The [Department distinguishes these measures](https://www.dcceew.gov.au/energy/security/australias-fuel-security/measures-of-liquid-fuel-stocks)
  from IEA net import cover and weekly stockholding measures. Figures
  exclude service stations and tankers outside domestic waters. Local
  availability and current supplies are unknown.
- Quote the workbook URL and UTC retrieval time. `latest_data` is the release
  month covered, which can differ from a requested historical month.
  Surface partial results and skipped cells or rows. Null means unknown.
  See [source notes](references/source-notes.md).

Credit “Australian Petroleum Statistics, Commonwealth of Australia 2026”
for the 2026 edition. Follow the downloaded workbook's Copyright sheet
for the edition used. It specifies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
except the Commonwealth Coat of Arms, agency logo, third-party content
and images of people. The [catalogue](https://data.gov.au/data/dataset/australian-petroleum-statistics)
lists [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
Tables were selected, joined by month and product and relabelled for output.
