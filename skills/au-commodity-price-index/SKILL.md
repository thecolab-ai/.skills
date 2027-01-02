---
name: au-commodity-price-index
description: "Look up Australia's monthly RBA Index of Commodity Prices by currency, including rural, non-rural, base metals, bulk and spot-based indexes. Excludes individual commodity prices and forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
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
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/csv/i2-data.csv"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian commodity price indexes

Use Python 3.10+ and Australia/Sydney time zone data from this directory.
Each call reads the entire [RBA I2 CSV](https://www.rba.gov.au/statistics/tables/csv/i2-data.csv).

```bash
python3 scripts/cli.py --currency AUD
python3 scripts/cli.py --month 2026-11 --currency SDR --json
python3 scripts/cli.py --month 2008-12
```

Omit `--month YYYY-MM` for the latest observation. Choose AUD, USD or SDR
(Special Drawing Rights) with `--currency`. Omit it for all three.
Every command supports `--json`.

Report the full title, currency basis, index level, base year, month,
publication date, retrieval time in UTC, source and attribution.
These are monthly averages in index points. Recent months are preliminary.
An early release can refer to a month still in progress. `meta.latest_data`
is the latest month with observations even for historical queries.

Keep the export and spot variants distinct. The spot versions use bulk
commodity spot prices and start in January 2009. No prices per tonne
or individual contracts are available. Report returned versus expected
series. For a partial result give the count, month and series IDs of
skipped observations across the file. Leave those values unknown.

Use the returned attribution with publication year. Source: RBA 2026 for
the filtered and reformatted fixture data.

[RBA Financial Data terms, section 5](https://www.rba.gov.au/copyright/)
allow personal and commercial use with attribution. Never imply RBA
endorsement. The RBA does not administer these figures as a benchmark.
Users bear the risk of use. Unlawful use and improper commercial exploitation
are prohibited, including deception and misattribution. If charging for
access, tell customers the RBA publishes the data free. Third-party material
requires permission or an applicable licence.

See [source notes](references/source-notes.md) for dates and checks.

RBA robots.txt excludes search and some asset paths but allows the sources used here.
