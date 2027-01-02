---
name: au-peto-stores
description: "Find Australian PetO store addresses, weekly opening times, holiday hours and listed services such as DIY dog wash, grooming and vet by suburb, postcode or state. No stock, booking or open-now checks."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "PetO"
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
  thecolab.source_url: "https://peto.com.au/find-a-peto-store"
  thecolab.allowed_domains: "peto.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# PetO Australia store finder

Read the [PetO store list](https://peto.com.au/find-a-peto-store) from this folder.

```bash
python3 scripts/cli.py --place 2015
python3 scripts/cli.py --state VIC --place Moorabbin --json
```

Omit filters for the full directory. A four-digit postcode matches exactly.
Other place text matches part of a store name or address, ignoring case.
State and territory codes are NSW, ACT, VIC, QLD, WA and TAS.

Keep the store link, address, local time zone and retrieval time (UTC).
Report weekly and holiday hours separately, preserving each service's headings,
closures and any unclear text. Store hours do not establish vet or grooming
hours. A missing service or holiday schedule means unknown. Never infer a
holiday year or whether a store is open now. No publication date is given.

See [source notes](references/source-notes.md) for directory coverage.
The public [site map](https://peto.com.au/sitemap.php) lists no general reuse
licence for the directory. Commercial reuse rights are unknown.
Observe the [robots.txt](https://peto.com.au/robots.txt) 10-second delay for
listed automated clients. The skill makes one request with local filtering.

Use `scripts/test_contract.py` offline and `scripts/smoke_test.py` for the
trimmed fixture and a live snapshot.
