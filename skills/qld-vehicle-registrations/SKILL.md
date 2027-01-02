---
name: qld-vehicle-registrations
description: "Count Queensland, Australia vehicle registration transactions by fuel type and calendar year. Use for electric, hybrid, petrol and diesel new registrations and transfers in published files since 2017. Excludes sales, the current fleet and individual records."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "transport"
  thecolab.source_owner: "Queensland Department of Transport and Main Roads"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.data.qld.gov.au/dataset/vehicle-registration-new-and-transfers-test"
  thecolab.allowed_domains: "www.data.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland vehicle registration transactions

Choose a calendar year from 2017 with two published files. Run
`scripts/cli.py` for all fuel types.

```bash
python3 skills/qld-vehicle-registrations/scripts/cli.py 2026
python3 skills/qld-vehicle-registrations/scripts/cli.py 2025 --json
```

- Quote the first and last recorded dates, fuel label and transaction type.
  These are published counts of transactions. A vehicle can appear more than
  once. A new registration does not establish a new vehicle sale.
- Keep Electric separate from Petrol And Electric and Diesel and Electric.
  The labels do not establish plug-in status. Missing groups are unknown.
- The monthly publication can lag. Use the dates even for past years.
  `paging_complete` covers the two files, with no promise of complete year
  coverage or current figures. See [source notes](references/source-notes.md).
- Record dates are Queensland calendar dates (AEST, UTC+10). Retrieval is UTC.
  No vehicle identifiers or individual transaction records are requested.

## Access and attribution

Credit Queensland Department of Transport and Main Roads,
[Vehicle Registration New and Transfers](https://www.data.qld.gov.au/dataset/vehicle-registration-new-and-transfers-test).
The portal lists [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The CLI groups and adds published transaction counts. The fixture retains
only two groups per file and adjusts the corresponding totals.

robots.txt disallows automated access to this path; check that your use is allowed.
The CLI makes three read-only Queensland Open Data API requests.

Run `scripts/test_contract.py` for offline checks and `scripts/smoke_test.py`
for fixtures and one year lookup. `scripts/provenance.py` formats results.

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.
