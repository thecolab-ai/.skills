---
name: tas-park-passes
description: "Tasmanian national park entry pass and Cradle Mountain shuttle prices in Australia. Read daily, Icon, holiday, annual and two-year prices by vehicle, person, family and concession where published. Includes duration and exclusions. No purchases, eligibility decisions, cost totals or camping fees."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Tasmania Parks and Wildlife Service"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://parks.tas.gov.au/explore-our-parks/know-before-you-go/park-passes-and-entry-fees"
  thecolab.allowed_domains: "parks.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tasmanian park passes and shuttle tickets

From this directory, read the [published park pass prices](https://parks.tas.gov.au/explore-our-parks/know-before-you-go/park-passes-and-entry-fees).
Omit the filter for all six tables or choose daily, icon, holiday, annual,
two-year or shuttle.

```bash
python3 scripts/cli.py --kind annual
python3 scripts/cli.py --kind shuttle --json
```

- Return the full heading, conditions and relevant category with each AUD
  price. Ordinary daily and Cradle Mountain Icon daily passes have different
  coverage. The annual table also lists a single park option.
- Keep concession and child conditions with the prices. A null concession
  means none shown. An inclusion without a price is tied to a pass.
  Never turn it into a free standalone ticket.
- Cite the page, its last modification (assumed Tasmania local time), and
  UTC retrieval time. The page gives no separate fee effective date. Other
  charges may apply for activities and campsites. Excludes off-road driver
  passes, eligibility determinations, totals and purchases.

© Tasmanian Government, Tasmania Parks and Wildlife Service.
[Copyright conditions](https://www.tas.gov.au/codi) allow non-commercial
downloading, printing and reproduction with attribution to the owner and
source location. Other uses require permission unless expressly licensed.
See [source notes](references/source-notes.md).

Tasmania Parks’ robots.txt excludes Meta-ExternalAgent and disallows crawling /search.
