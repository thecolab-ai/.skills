---
name: au-horticulture
description: "Find Australian fruit, vegetable, nut and wine grape production or crush in tonnes and farm gate values in AUD millions by crop, state and financial year in the latest ABS horticulture workbook. No per-tonne prices or forecasts."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Australian Bureau of Statistics"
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
  thecolab.source_url: "https://www.abs.gov.au/statistics/industry/agriculture/australian-agriculture-horticulture/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian horticulture production and farm gate values

Read the latest [ABS horticulture release](https://www.abs.gov.au/statistics/industry/agriculture/australian-agriculture-horticulture/latest-release)
for five financial years of crop estimates. Tables 2 through 6 cover
fruit, vegetables, nuts, other horticulture and wine grapes.

```bash
python3 scripts/cli.py --crop bananas --region Australia
python3 scripts/cli.py --crop "wine grapes" --region ACT --json
```

Search by part of a crop name and an exact state or territory name or
abbreviation, ignoring case. Australia selects published national estimates.
Omit either filter to include all available entries for that dimension.

- Keep each item's financial years, region and units together. Production
  and wine grape crush are in tonnes. Farm gate value is a total in millions
  of Australian dollars. No market quotes, per-tonne prices or forecasts.
- Report `na` (JSON null) as unavailable. Zero is a reported value. Some
  crops have only a value series or no published estimate for a region.
- Cite the workbook, publishers, latest financial year, Canberra release
  date and UTC retrieval time. Flag releases over 400 days old as stale.
  Give matched and total counts and flag any partial result with skipped rows.
- Invalid input or no match exits 2, missing time zone data 3, blocked or
  rate limited 4, network failure 5 and unverifiable data 6.

© Commonwealth of Australia. Credit ABS, Horticulture Innovation Australia
Limited and Wine Australia Corporation (wine grapes). [ABS copyright terms](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
apply CC BY 4.0 with exclusions including third-party material. Check
permission with the suppliers before reuse, including commercial use.
See [source notes](references/source-notes.md).
