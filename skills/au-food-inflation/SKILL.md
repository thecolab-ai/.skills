---
name: au-food-inflation
description: "Look up Australian food inflation in the latest ABS monthly Consumer Price Index. Get original monthly and annual percentage changes for eggs, milk, bread, meat, fruit, vegetables, drinks and takeaway across the eight capital cities. No dollar prices, individual cities or forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "statistics"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/consumer-price-index-australia/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian food inflation

Run with Python 3.10+, Australia/Sydney time zone data and the repository's
lib/nzfetch.py. One request reads the [latest ABS CPI release](https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/consumer-price-index-australia/latest-release)
and one downloads Table 3. No key required.

```bash
python3 skills/au-food-inflation/scripts/cli.py --match milk --json
python3 skills/au-food-inflation/scripts/cli.py --match eggs
python3 skills/au-food-inflation/scripts/cli.py --json
```

- Omit `--match` for all food series. It matches a case-insensitive substring
  of the ABS category, so check the label and preserve multiple matches.
  The list includes overlapping groups and their components. Never sum them.
- Give the category, reference month (`meta.latest_data`) and original
  weighted average of eight Australian capital cities. Monthly change is
  against the preceding month. Annual change is against the same month
  a year earlier. Both fields are ABS percentages, including the sign.
  These measure price movements and cannot establish a shelf price.
- Include the Table 3 source URL, release date and UTC retrieval time.
  Release dates use the Australian calendar (Sydney time). A new month
  may be pending on the scheduled release date. No pagination.
- Invalid input or no match exits 2, missing zone data 3, blocks 4,
  network failures 5 and stale or changed data 6.

Credit the Australian Bureau of Statistics, Consumer Price Index, Australia,
Table 3. [ABS copyright terms](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer)
apply CC BY 4.0 with exceptions including third-party content, microdata and
branding. This lookup selects and reformats published values.
See [source notes](references/source-notes.md) for workbook checks. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for a live check.
