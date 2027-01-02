---
name: nz-cemetery-hours
description: "Check New Zealand cemetery visiting hours and seasonal vehicle gate times published by Palmerston North, Upper Hutt, Tauranga and Waipā councils. Hours only. No record searches, office or service schedules, or live gate status."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato,bay-of-plenty,manawatu-whanganui,wellington"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Palmerston North, Upper Hutt, Tauranga and Waipā councils"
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
  thecolab.source_url: "https://www.pncc.govt.nz/Services/Cemeteries-and-cremation"
  thecolab.allowed_domains: "www.pncc.govt.nz,www.upperhutt.govt.nz,www.tauranga.govt.nz,www.waipadc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ cemetery visiting hours

Read one council's published grounds or gate hours from this directory.

```bash
python3 scripts/cli.py palmerston-north
python3 scripts/cli.py upper-hutt --json
python3 scripts/cli.py tauranga --json
python3 scripts/cli.py waipa --json
python3 scripts/cli.py "Pyes Pa" --json
```

The covered cemetery names below also select their council's schedules.
Keep the named grounds with each rule. A site name never expands coverage.

- [Palmerston North](https://www.pncc.govt.nz/Services/Cemeteries-and-cremation) groups Kelvin Grove, Terrace End and Ashhurst.
- [Upper Hutt](https://www.upperhutt.govt.nz/services/akatarawa-cemetery/visit-cemetery) covers Akatārawa gates.
- [Tauranga](https://www.tauranga.govt.nz/services/cemeteries) gives visiting hours for Pyes Pā Memorial Park only. Keep the council's summer and winter labels.
- [Waipā](https://www.waipadc.govt.nz/our-services/cemeteries) distinguishes general visits from vehicle gates at Te Awamutu, Hautapu and Leamington. Return both schedules together when available. This site refuses some cloud servers with HTTP 405 (exit 4). Run it from a home connection.

Cite the council, copyright, source URL and UTC retrieval time. These schedules
are undated and use local Pacific/Auckland time. Preserve day and season
qualifiers. Current access, exceptions and unscheduled closures are unknown.
No open-now verdict, office hours, service times or records searches.

JSON `meta.total` counts readable schedules on the selected page. If a
Waipā schedule fails verification, include `meta.note` with the remaining
schedule. Never apply visiting hours to vehicles. An unrecognised page or
no readable schedule produces an error. See [source notes](references/source-notes.md).

## Reuse

- [Palmerston North](https://www.pncc.govt.nz/SiteInfo/TermsConditions) describes
  most council material as Creative Commons with written attribution. The page links
  the general Creative Commons site. Check the specific licence and exceptions,
  including third-party content and emblems, before reuse.
- [Upper Hutt terms](https://www.upperhutt.govt.nz/site-footer/Sub-Footer-Links/Terms-and-conditions/Terms-and-conditions) permit personal, informational, non-commercial use of council content only. Third-party material is excluded.
- [Tauranga terms of use](https://www.tauranga.govt.nz/terms-of-use) restrict use to personal, informational and non-commercial purposes. Reproduce accurately, avoid derogatory or misleading use, and credit Tauranga City Council and copyright. External content retains its own rights. Do not frame, reproduce or reformat council material on another site without express written permission.
- [Waipā terms](https://www.waipadc.govt.nz/terms-and-conditions) allow personal, informational and non-commercial use only. Acknowledge source and copyright.

The Palmerston North and Upper Hutt robots.txt exclusions do not cover the visiting pages used here. Waipā asks for seven seconds between requests.
