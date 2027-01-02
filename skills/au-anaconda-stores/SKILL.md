---
name: au-anaconda-stores
description: "Find Australian Anaconda store pages by state or suburb name. Look up standard trading hours, yearless special hours, street address, telephone and listed services such as gas filling or a bike workshop. No open-now or stock checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Anaconda Group"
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
  thecolab.source_url: "https://www.anacondastores.com/en-au/store-finder"
  thecolab.allowed_domains: "www.anacondastores.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Anaconda Australian store hours and services

Use the two-letter or three-letter state or territory code for a directory
of branch links. For one shop, use its exact place label from that listing
or its store ID. Hyphens and spaces are equivalent. Run from this folder.

```bash
python3 scripts/cli.py --state NT
python3 scripts/cli.py --store a043
python3 scripts/cli.py --store Bayswater --json
```

- Report the link and retrieval time in UTC. The store's local wall times
  follow local daylight saving where applicable. Queensland, WA and NT
  do not observe daylight saving.
- Report standard hours alongside relevant special hours. Preserve weekday,
  month, day, occasion and any closure as printed. Special dates omit the year.
  Never infer the year or say a branch is open now. A null special schedule
  leaves holiday hours unknown.
- A service listing does not establish availability today. Keep service names
  distinct, for example Bike Build and Bike Workshop.
- `listed` counts branch links in the [sitemap](https://www.anacondastores.com/en-au/sitemap/store/store-sitemap.xml).
  `total` and `returned` count matches. No paging. Coverage is partial.
  A missing listing does not establish that a store is closed. `latest_data`
  is the latest sitemap modification date among matches. There is no published
  hours update timestamp.

[Anaconda terms](https://www.anacondastores.com/en-au/terms-and-conditions)
limit site use, downloading and printing to personal, non-commercial purposes.
Anaconda retains intellectual property rights. No open licence is stated.
See [source notes](references/source-notes.md) for parsing and tests.
