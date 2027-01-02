---
name: auckland-clycycles
description: "Find Clycycles bike and e-bike service packages in Henderson, Auckland, New Zealand, with inclusions and individual repair labour prices for brakes, tyres and other work. No quotes, diagnosis or appointments."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Clycycles Bicycle Services"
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
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.clycycles.co.nz/servicing"
  thecolab.allowed_domains: "www.clycycles.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Clycycles Bicycle Services

Use the [Henderson workshop menu](https://www.clycycles.co.nz/servicing).
Run from this directory.

```sh
python3 scripts/cli.py services
python3 scripts/cli.py labour --repair brake --json
```

- `services` returns the packages together. Full includes Basic and Deluxe
  includes Full. Keep each price with its inclusions. Only use an e-bike
  price where the workshop labels one explicitly.
- `labour` returns the individual rates. Optionally filter by a repair name
  substring, ignoring case. Preserve “from”, “per brake” and hub drive
  qualifiers. Report how many matched the selected menu.
- Include the e-bike scope, package and labour terms from metadata.
  Electrical work is limited to e-bikes sold by the shop. Individual labour
  excludes parts. Charges can vary with other work or a service.
- Quote the source URL and retrieval time in UTC. The schedule is undated.
  NZD is assumed. GST and final cost are unknown. No diagnosis or booking.
  Bad input or no match exits 2, blocked access 4, network failure 5 and
  an incomplete or changed menu 6.

## Terms

[Clycycles Bicycle Services](https://www.clycycles.co.nz/servicing)
shows a copyright notice. Its [returns policy](https://www.clycycles.co.nz/returns-policy)
covers returns. No website terms link, open licence or commercial reuse
permission identified. Check permission for reuse. MIT covers the code.
See [source notes](references/source-notes.md).
