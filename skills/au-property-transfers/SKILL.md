---
name: au-property-transfers
description: "Australian ABS quarterly median sale prices and transfer counts for established houses and attached dwellings by capital city and rest of state. Latest or historical quarter since September 2003. No suburb figures, valuations or price index."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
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
  thecolab.source_url: "https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/total-value-dwellings/latest-release"
  thecolab.allowed_domains: "www.abs.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian residential property transfers

Read Table 2 from the latest [ABS Total Value of Dwellings](https://www.abs.gov.au/statistics/economy/price-indexes-and-inflation/total-value-dwellings/latest-release).
Python 3.10+ from the library root. Two public requests read the release
and its spreadsheet. No paging.

```bash
python3 skills/au-property-transfers/scripts/cli.py --area Sydney
python3 skills/au-property-transfers/scripts/cli.py --area "Rest of NSW" --quarter 2026-06 --json
python3 skills/au-property-transfers/scripts/cli.py --quarter 2003-09 --area Canberra
```

- Omit `--area` for all 15 areas. Choose Sydney, Melbourne, Brisbane,
  Adelaide, Perth, Hobart, Darwin, Canberra or Rest of NSW, Vic, Qld,
  SA, WA, Tas or NT. Capital and rest are separate markets.
- `--quarter` is the ending month YYYY-MM (03, 06, 09 or 12) from
  September 2003 when all series are available. Defaults to latest.
  Quote `quarter_ending`, release date, workbook URL and UTC retrieval.
  `latest_data` is the latest quarter in the file. Dates are calendar
  dates. Flag stale risk when `release_due` is true in Australia/Sydney.
- Report established houses and attached dwellings separately. Medians
  are **thousands of AUD** to one decimal. Counts are transfers.
  Unstratified medians depend on the mix sold. Latest quarter preliminary,
  last ten subject to revision. No individual valuation or index.
  `total` counts all areas. `returned` counts selected areas.
- See [source notes](references/source-notes.md) for checks and limits.

Credit the Australian Bureau of Statistics. [ABS copyright](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
generally provides ABS content under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
excluding third-party material. This lookup regroups ABS aggregate series.
Check the [CoreLogic and state notices](https://www.abs.gov.au/methodologies/total-value-dwellings-methodology/sep-quarter-2026)
and the release-specific methodology before reuse. Underlying sales data
have separate rights, including consent requirements for Victorian and
ACT data. Queensland data cannot be used for direct marketing or in
breach of privacy law. No underlying sale records are provided.
