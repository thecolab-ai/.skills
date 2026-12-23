---
name: nz-dump-stations
description: "Find campervan toilet and wastewater dump stations in New Zealand’s Thames-Coromandel and Selwyn districts. Look up addresses, published directions, charges and closure notes. Only these two councils, no real-time availability, drinking water or camping permission."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "travel"
  thecolab.source_owner: "Thames-Coromandel District Council and Selwyn District Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.tcdc.govt.nz/Facilities-and-Recreation/Dump-Stations"
  thecolab.allowed_domains: "www.tcdc.govt.nz,www.selwyn.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Campervan waste dump stations

Choose one district. These two councils publish separate lists.
Run from the repository root with or without `--json`.

```bash
python3 skills/nz-dump-stations/scripts/cli.py coromandel --query Whangamata
python3 skills/nz-dump-stations/scripts/cli.py selwyn --query Rolleston --json
```

Omit `--query` to see the district list. It matches part of a heading
or listing including directions, ignoring case and macrons. Notices
stay with every search and are separate from the named entries.
No match gives an error. Report the area, full listing, conditions,
source URL and UTC retrieval time. Both pages are undated. Treat
reported access and prices (NZD) as unconfirmed.

- [Thames-Coromandel](https://www.tcdc.govt.nz/Facilities-and-Recreation/Dump-Stations)
  distinguishes council facilities from camps and holiday parks.
  Keep non-guest charges and any specific price with the listing.
- [Selwyn](https://www.selwyn.govt.nz/recreation-And-facilities/camping-and-caravaning/dump-stations)
  names nine sites and mentions seven free facilities. It does not
  identify which seven. Report the discrepancy and the separate BP
  closure note. The Rolleston Link Drive listing is a different site.

`meta.total` counts named entries on one unpaginated council page,
`returned` counts matches. Neither count establishes how many are
open, free or suitable for a vehicle. No drinking water, overnight
camping or nationwide coverage. See `references/source-notes.md`.

[Thames-Coromandel terms](https://www.tcdc.govt.nz/Site-Footer/Sub-Footer-Links/Disclaimer/Terms-and-Conditions)
permit lawful non-commercial personal access, viewing and printing only.
Council copyright. No modification, copying, reproduction or republication
without written authority. No commercial exploitation.

[Selwyn copyright](https://www.selwyn.govt.nz/home/site-details/copyright)
allows unaltered use with source and copyright acknowledgement.
© Selwyn District Council. Third-party material and protected emblems
are excluded. Its [disclaimer](https://www.selwyn.govt.nz/home/site-details/disclaimer)
gives no warranty of accuracy or currency.
