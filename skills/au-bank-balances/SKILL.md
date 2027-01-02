---
name: au-bank-balances
description: "Australian banks’ aggregate loan and deposit balances in the latest APRA monthly statistics. Search an institution for household deposits, owner-occupied and investment housing, credit cards and other sectors on Australian books. No personal balances, rates or group accounts."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Prudential Regulation Authority"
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
  thecolab.source_url: "https://www.apra.gov.au/news-and-publications/monthly-authorised-deposit-taking-institution-statistics"
  thecolab.allowed_domains: "www.apra.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian bank deposits and lending

Read APRA's [Monthly Authorised Deposit-taking Institution Statistics](https://www.apra.gov.au/news-and-publications/monthly-authorised-deposit-taking-institution-statistics)
and the linked monthly workbook. Run from the repository root with Python
3.10+ and Australia/Sydney time zone data.

```bash
python3 skills/au-bank-balances/scripts/cli.py "Commonwealth Bank"
python3 skills/au-bank-balances/scripts/cli.py "Macquarie Bank" --json
python3 skills/au-bank-balances/scripts/cli.py Westpac --json
```

- Search for part of the legal institution name, case insensitive.
  Retain all matches. A brand name can be absent. The total counts the
  selected ADIs in the workbook. There is one page and one download.
- Report the institution, reference month (`latest_data`), publication
  date, workbook link and UTC retrieval time. On or after the scheduled
  next release in Sydney, `release_due` flags a potentially stale edition.
- These are unconsolidated Australian books. Quote **AUD millions**.
  Table 2 covers loans and finance leases. The four household measures
  include separate owner-occupied and investment housing. Table 4 covers
  deposits. Keep resident totals separate from their component sectors.
  The intra-group loan column is omitted.
- Use numeric strings as published to tenths of a million. Excel may display
  rounded whole millions. A published zero can reflect rounding. Missing
  requested amounts fail the lookup. These data cannot establish customer
  balances or a bank's financial health.
  See [source notes](references/source-notes.md).

© Australian Prudential Regulation Authority. The workbook Notes specify
[CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
Credit APRA and link the licence. This lookup joins two tables, selects
columns and normalises numeric precision. Do not imply endorsement.
See also [APRA copyright](https://www.apra.gov.au/copyright).

APRA robots.txt excludes /search/ and /search? paths, which this command avoids.
