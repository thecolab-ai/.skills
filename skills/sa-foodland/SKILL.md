---
name: sa-foodland
description: "Look up Foodland supermarket trading hours, addresses and phone numbers in South Australia and Broken Hill, NSW. Search by store name, suburb or postcode. Weekly hours and generic public holiday listings only, without live open status or specific holiday dates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "sa,nsw"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Foodland SA"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.foodlandsa.com.au/stores/"
  thecolab.allowed_domains: "www.foodlandsa.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Foodland SA trading hours

Use Python 3.10+ and the repository's lib/nzfetch.py. One public request
per command. No key required. Allow 10 seconds between requests as indicated
in [robots.txt](https://www.foodlandsa.com.au/robots.txt).

```bash
python3 skills/sa-foodland/scripts/cli.py find Norwood --json
python3 skills/sa-foodland/scripts/cli.py find 2880
```

Search by a case-insensitive substring of the store name or street address.
A numeric query matches an exact four-digit postcode. Return all matches
from the single directory page and distinguish branches by address.
No match or invalid input exits 2. A block, network failure or changed
page exits 4, 5 or 6 respectively.

- Give the regular weekly hours in local store time (Australia/Adelaide or
  Australia/Broken_Hill, ACST or ACDT with daylight saving). Missing entries
  are unknown. Do not infer the store is closed.
- The generic Public Holiday row does not confirm hours on any particular
  date. No live open status or dated exceptions are available here. Include
  the store phone where listed (null if absent) for holiday enquiries.
- Include the source URL and UTC retrieval time. The directory supplies
  no effective date or update time, so `data_date` is null. `directory_total`
  counts stores before filtering. `total` counts all matches.

[Foodland SA's directory](https://www.foodlandsa.com.au/stores/) carries
a Foodland SA copyright notice. No reuse licence or commercial permission
was identified. See [source notes](references/source-notes.md) for parsing
assumptions. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py`
for a bounded live check.
