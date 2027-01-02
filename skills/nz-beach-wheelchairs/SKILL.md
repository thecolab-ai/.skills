---
name: nz-beach-wheelchairs
description: "Check New Zealand beach wheelchair hire notices in Tauranga and Horowhenua, including all-terrain rollators and Tauranga beach mat locations. Returns council equipment and booking text. No reservations, live inventory or safety advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "bay-of-plenty,manawatu-whanganui"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Tauranga City Council and Horowhenua District Council"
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
  thecolab.source_url: "https://www.tauranga.govt.nz/culture-and-community/strengthening-community/accessibility/beach-wheelchairs"
  thecolab.allowed_domains: "www.tauranga.govt.nz,www.horowhenua.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ beach wheelchair hire notices

Read the councils' public service pages from this skill directory.

```bash
python3 scripts/cli.py tauranga
python3 scripts/cli.py horowhenua --json
```

- **Tauranga** returns the [wheelchair notice](https://www.tauranga.govt.nz/culture-and-community/strengthening-community/accessibility/beach-wheelchairs),
  separate providers mentioned by the council, and [mat locations](https://www.tauranga.govt.nz/culture-and-community/strengthening-community/accessibility/beach-access-mats).
  Quote any suspension with the service name. The general mat page can mention
  wheelchairs even during a suspension. Keep other providers distinct from
  council equipment. The locations are listed sites only.
- **Horowhenua** returns the [equipment, hire and booking text](https://www.horowhenua.govt.nz/CommunityPlaces/Community-Services/Health-Disability/All-Terrain-Mobility-Aids).
  Keep equipment counts distinct from current stock. Refer to the council page
  for its booking link and precautions. The skill does not open forms or PDFs.
- Cite council, copyright, source URLs and each section's UTC retrieval time.
  Both pages and the separate mat list are undated. Availability, deployment,
  suitability and current terms are unknown. No reservations or safety advice.
  JSON `meta.total` counts selected sections. Each page is unpaged, with
  partial coverage of its contents. Changed layouts and failed companion
  requests give an error. See [source notes](references/source-notes.md).

## Reuse

- [Tauranga terms of use](https://www.tauranga.govt.nz/terms-of-use) restrict use to personal, informational and non-commercial purposes. Reproduce accurately, avoid derogatory or misleading use, and credit Tauranga City Council and copyright. External content retains its own rights. Do not frame, reproduce or reformat council material on another site without express written permission.
- [Horowhenua copyright](https://www.horowhenua.govt.nz/General-Pages/Disclaimer-and-Copyright) allows printing individual pages and downloading a single copy for personal, non-commercial use. Reproduce accurately, avoid misleading or derogatory use and acknowledge the source and council copyright.
