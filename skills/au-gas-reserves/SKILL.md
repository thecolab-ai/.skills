---
name: au-gas-reserves
description: "Look up reported Australian gas reserves and contingent resources by Gas Bulletin Board field name, field ID or interest ID. Shows developed and undeveloped 1P, 2P, 3P and 2C separately, with maturity and expected barriers. No ownership, field totals or supply forecasts."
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
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/GBB/GasBBReservesAndResources.csv"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian gas reserves

Use Python 3 to read [AEMO Gas Bulletin Board reserves and resources](https://nemweb.com.au/Reports/Current/GBB/GasBBReservesAndResources.csv).
Select an exact field name (ignoring case, apostrophes and surrounding spaces), field ID or field interest
ID. Without filters the command lists all reported interests.

```bash
python3 skills/au-gas-reserves/scripts/cli.py --field Moomba
python3 skills/au-gas-reserves/scripts/cli.py --interest 830039 --json
python3 skills/au-gas-reserves/scripts/cli.py --field Snowball
```

- Quote field and interest IDs with each estimate in petajoules (PJ).
  Keep 1P, 2P and 3P estimates separate, split by development status.
  Show 2C contingent resources separately. Never sum overlapping estimates
  or infer available supply. A name can refer to several field IDs.
- Give the effective date, submission version (AEST, UTC+10) and UTC
  retrieval time. Flag partial, old or decreasing estimates as returned.
  Quote any exclusions in the warning. Future-only interests and interests
  with unverifiable dates or conflicting submissions are left out.
  Unknown values are null. Reported zeros are preserved.
- Include reported 2P and 2C maturity subclasses and minimum and maximum
  dates when relevant. Quote expected 2C barriers and the resource estimate
  method as submitted. These dates do not guarantee production.
- See [source notes](references/source-notes.md) for version selection
  and coverage limits.

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, Gas Bulletin Board reserves and
resources, including the fixture excerpt retrieved 23 December 2026.

A complete CSV header followed by a line ending and no records returns an empty list. Coverage and measurements remain unknown. Malformed files fail validation.
