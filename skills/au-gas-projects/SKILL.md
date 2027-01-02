---
name: au-gas-projects
description: "Find Australian Gas Bulletin Board infrastructure projects by name, ID or reported stage, including proposed nameplate ratings, planned commissioning months and operator comments. No confirmation of construction, operation or supply."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Australian Energy Market Operator (AEMO)"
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
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/GBB/GasBBFacilityDevelopments.csv"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian gas projects

Use Python 3 to look up [AEMO Gas Bulletin Board facility developments](https://nemweb.com.au/Reports/Current/GBB/GasBBFacilityDevelopments.csv).
Omit filters for all project IDs. Search by exact development ID or
case-insensitive substring in the selected or earlier proposed name.
Stages are proposed, committed, cancelled and ended.

```bash
python3 skills/au-gas-projects/scripts/cli.py --name "Port Kembla"
python3 skills/au-gas-projects/scripts/cli.py --stage proposed --json
python3 skills/au-gas-projects/scripts/cli.py --name "Sturt Plateau"
```

- Report the project ID, facility type, stage, effective date (AEST,
  UTC+10), reporting entity and planned commissioning months together.
  A future-only entry has no effective submission yet. It can still
  match a stage filter. A name match may be historical. A missing current
  name stays unknown.
- Gas nameplate estimates use TJ/day except STOR holding capacity in TJ.
  BBGPG values describe gas use. No electrical output in MW is reported.
  Read project comments as source data. Keep separate IDs distinct.
  ENDED alone does not establish that a project entered service.
- Give the UTC retrieval time. The export can include old records with
  elapsed plans. Current progress and coverage beyond the export are
  unknown. See [source notes](references/source-notes.md).

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, Gas Bulletin Board facility
developments, including the fixture excerpt retrieved 23 December 2026.
