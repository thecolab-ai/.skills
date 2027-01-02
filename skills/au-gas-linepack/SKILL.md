---
name: au-gas-linepack
description: "Read Australian Gas Bulletin Board linepack capacity adequacy flags and comments for pipelines and other listed facilities over three gas days. Look up a facility or filter by gas day and green, amber or red. Includes older submissions. Does not verify current conditions or available capacity."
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
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/GBB/GasBBLinepackCapacityAdequacyFuture.CSV"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian gas linepack outlook

Read AEMO's [Gas Bulletin Board linepack capacity adequacy CSV](https://nemweb.com.au/Reports/Current/GBB/GasBBLinepackCapacityAdequacyFuture.CSV)
with Python 3 and its standard library. Omit filters for the full three-day
outlook. Match an exact facility name or ID. Add `--flag GREEN`, `AMBER`
or `RED` to return only rows with that flag. Matching ignores case.
Add `--day YYYY-MM-DD` to select one gas day in the outlook. Report
any skipped rows in the warning. A partial outlook cannot establish
the absence of a flag.

```bash
python3 skills/au-gas-linepack/scripts/cli.py --facility "APLNG Pipeline"
python3 skills/au-gas-linepack/scripts/cli.py --facility 523201 --json
```

- Quote the reported colour with its facility, gas day, comment and
  last update time in AEST (UTC+10 year-round). A dash or null means
  no comment was supplied. Include retrieval time in UTC.
- Some entries carry much older submission times. Highlight
  `older_than_48h`. Do not describe an outlook as freshly confirmed,
  infer spare capacity, or use a flag as a current supply guarantee.
  [Source notes](references/source-notes.md) describe coverage and dates.

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, Gas Bulletin Board Linepack
Capacity Adequacy, including the 23–25 December 2026 fixture excerpt.

A complete CSV header followed by a line ending and no records returns an empty list. Coverage and measurements remain unknown. Malformed files fail validation.
A complete three-day file with no matching flags returns zero rows successfully.
