---
name: nt-alcohol-supply
description: "Look up Northern Territory, Australia wholesale alcohol supply by quarter, region and product type in litres of pure alcohol content. Excludes retail sales, individual businesses and personal consumption."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "government"
  thecolab.source_owner: "Northern Territory Government"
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
  thecolab.source_url: "https://data.nt.gov.au/dataset/wholesale-alcohol-supply-by-quarter-2026"
  thecolab.allowed_domains: "data.nt.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northern Territory wholesale alcohol supply

Read a calendar year's [NT Government quarterly data](https://data.nt.gov.au/dataset/wholesale-alcohol-supply-by-quarter-2026) with Python 3.10+ and network access.

```bash
python3 scripts/cli.py --year 2026 --region "Alice Springs" --quarter 2 --json
python3 scripts/cli.py --year 2025 --region Palmerston
python3 scripts/cli.py --year 2026 --quarter 1 --json
```

- Choose a published year from 2021 onwards. Omit both optional filters for all reported quarters and regions. Quarter numbers run from 1 to 4. Region names ignore case. Choose Alice Springs, Darwin, Katherine, Nhulunbuy, NT Balance, Palmerston or Tennant Creek. NT Balance is a separate region.
- Each result gives **litres of pure alcohol content (PAC)** by product and the workbook's own total. Values describe supplies by NT licensed wholesalers to NT licensed retailers. `meta.pac_fractions` gives the assumed alcohol fractions in workbook note 6 (0.048 means 4.8%). Null means unavailable or ambiguous. Negative figures represent returns. Exclude other supply channels, consumption estimates and individual licensee volumes.
- Report the calendar quarter ending date (Northern Territory, ACST), source URL, portal update date and UTC retrieval time. Figures may be revised. `latest_data` is the last quarter covered by the requested workbook. The 2026 release checked on 23 December covered only January through June.
- Quote `returned` out of `total` expected region-quarter pairs. If `partial`, give `skipped_count` and name every unknown pair in `skipped`. List any `unidentified_rows` separately. Those rows may account for gaps.

Credit the Northern Territory Government, Wholesale Alcohol Supply by Quarter, [Creative Commons Attribution](http://www.opendefinition.org/licenses/cc-by) as linked by the portal. This skill extracts, filters and reformats published regional data. See [source notes](references/source-notes.md).

The data.nt.gov.au robots.txt excludes /api/ and asks for ten seconds between requests to the portal.
