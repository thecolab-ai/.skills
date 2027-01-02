---
name: au-power-generation
description: "Look up Australian National Electricity Market generator and battery power in MW by station name or dispatch unit ID (DUID), or see fuel totals for units AEMO maps in its weekly generator list. Uses the latest five-minute SCADA report. Excludes rooftop estimates, WA and NT. Coverage can be partial."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw,vic,qld,sa,tas"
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
  thecolab.source_url: "https://nemweb.com.au/Reports/Current/Dispatch_SCADA/"
  thecolab.allowed_domains: "nemweb.com.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian power generation by unit and energy source

Use the Python 3 standard-library CLI for the latest [NEM dispatch SCADA
report](https://nemweb.com.au/Reports/Current/Dispatch_SCADA/).
Omit filters for totals grouped by AEMO energy source. Use `--duid` for
one exact unit ID or `--station` for a name fragment in the weekly list.
Check the returned station names as a fragment can match several stations.

```bash
python3 skills/au-power-generation/scripts/cli.py
python3 skills/au-power-generation/scripts/cli.py --duid YWPS4 --json
python3 skills/au-power-generation/scripts/cli.py --station Yallourn --json
```

- Report signed instantaneous MW at the **start** of the five-minute
  interval. Use AEST (UTC+10 all year). Keep negative values. These
  readings can include loads and storage. They cannot establish MWh,
  gross generation or the full grid fuel mix.
- State how many units matched the [weekly generator file](https://nemweb.com.au/Reports/Current/CDEII/CO2EII_AVAILABLE_GENERATORS.CSV)
  and its date. Unmatched and ambiguous readings have separate totals.
  One DUID can cover multiple fuels. Never assign its MW to each fuel.
- Report any skipped records. For station lookups, mention listed IDs
  without readings separately. Their power is unknown. A station absent
  from the weekly file may still have a SCADA reading under its DUID.
- Preserve both source URLs and the UTC retrieval time. JSON represents
  MW as decimal strings. See [field definitions](references/source-notes.md).

[AEMO copyright permissions](https://www.aemo.com.au/privacy-and-legal-notices/copyright-permissions)
allow use for any purpose with accurate attribution of AEMO and its material.
Confidential and third-party-owned commissioned reports are excluded.
Credit Australian Energy Market Operator, Dispatch SCADA and CO2EII Available
Generators, including the 23 December 2026 fixture excerpts with adjusted
row counts.
