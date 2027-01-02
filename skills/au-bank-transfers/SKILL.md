---
name: au-bank-transfers
description: "Look up Australian monthly payment counts and values for direct credits, direct debits, direct entry, NPP, PayID, PayTo and X2P1 in RBA C6.1. National statistics only. Cannot trace transactions or check a PayID."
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
  thecolab.source_url: "https://www.rba.gov.au/statistics/tables/csv/c6.1-data.csv"
  thecolab.allowed_domains: "www.rba.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian bank transfers

Run from this directory with Python 3.10+ and Australia/Sydney time zone data.
Every call reads the entire [RBA C6.1 CSV](https://www.rba.gov.au/statistics/tables/csv/c6.1-data.csv).

```bash
python3 scripts/cli.py
python3 scripts/cli.py --month 2023-02 --json
python3 scripts/cli.py --month 2018-01
```

Omit `--month YYYY-MM` for the latest observation. All commands support
`--json`. Quote the series ID and full title, month end, units, publication
date, attribution, source URL and UTC retrieval time. `meta.latest_data`
is the latest month end in the file. Report returned versus expected series.
If `partial` is true, count and name the skipped months and series as
unknown. Gaps can concern months outside the query.

- Use the original monthly figures. Counts are in thousands of payments,
  values in millions of Australian dollars. Totals and components overlap.
  Never add payments addressed to a PayID to the New Payments Platform
  (NPP) total. PayTo is a payment service, PayID an addressing method.
- Direct entry includes credit and debit transfers. Credit transfers include
  all BPAY transactions from March 2008. NPP series start in February
  2018 and PayID and PayTo figures in February 2023. Earlier omissions
  give no evidence of zero activity.
- Keep the X2P1 service label when quoting that series. The Osko brand
  also covers basic single credit transfers from December 2026. Check
  [series breaks](https://www.rba.gov.au/statistics/tables/csv/c6.1-series-breaks.csv)
  before comparing months. See [source notes](references/source-notes.md).

Use the returned attribution with publication year. Source: RBA 2026 for
the filtered and reformatted fixture data.

[RBA Financial Data terms, section 5](https://www.rba.gov.au/copyright/)
allow personal and commercial use with attribution. Never imply RBA
endorsement. The RBA does not administer these figures as a benchmark.
Users bear the risk of use. Unlawful use and improper commercial exploitation
are prohibited, including deception and misattribution. If charging for
access, tell customers the RBA publishes the data free. Third-party material
requires permission or an applicable licence.

RBA robots.txt excludes search and some asset paths but allows the sources used here.
