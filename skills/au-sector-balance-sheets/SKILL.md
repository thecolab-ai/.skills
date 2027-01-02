---
name: au-sector-balance-sheets
description: "Look up quarterly Australian household net worth, assets, liabilities, dwelling stock and private non-financial company balance sheet figures in RBA Table E1. National totals only. Excludes personal wealth, company accounts and income ratios."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Reserve Bank of Australia"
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
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/csv/e1-data.csv"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian household and business balance sheets

Run in this directory with Python 3.10+ and time zone data.

```bash
python3 scripts/cli.py --sector household
python3 scripts/cli.py --sector business --quarter 2026-Q2 --json
python3 scripts/cli.py --quarter 1988-Q2
```

[RBA Table E1](https://www.rba.gov.au/statistics/tables/csv/e1-data.csv) defaults to both sectors
in the latest published quarter. Select a calendar quarter from 1988-Q2
with `--quarter YYYY-Qn`. Add `--json` to any lookup.

- Households include unincorporated enterprises. Household assets include
  consumer durables, residential land and dwellings. The RBA's totals
  differ from the ABS household asset definitions.
- Business covers private non-financial corporations. E1 gives financial
  assets and liabilities including equities. It does not give company
  net worth.
- Use current-price AUD **billions** for balances, thousands for dwelling
  stock and year-ended per cent for its growth. These are national,
  original series. Use the published totals as components are rounded.

Report the quarter end, publication date, source link, UTC retrieval time,
coverage and units. Flag partial results and any skipped records. A null
before a series starts is unavailable. Other nulls are unknown.

Credit the RBA with publication year and the Australian Bureau of
Statistics as in `meta.attribution`. Data and fixtures are filtered extracts.
[RBA Financial Data terms, section 5](https://www.rba.gov.au/copyright/)
permit personal and commercial use with attribution and without any
suggestion of endorsement. The RBA prohibits improper commercial
exploitation, including misattribution and charging for access without
telling customers that the RBA publishes the data free. Third-party
material requires its own permission or applicable licence. The RBA
does not administer these figures as a financial benchmark.
[ABS copyright terms](https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons)
apply [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) to covered
data, excluding logos, the Commonwealth Coat of Arms, trade marks,
microdata, specified brands and artwork, and third-party material.
See [source notes](references/source-notes.md).

RBA robots.txt excludes search and some asset paths but allows the sources used here.
