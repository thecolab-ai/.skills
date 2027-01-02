---
name: au-operating-mines
description: "Find Australian mine sites by name, state or map area in Geoscience Australia’s operating, developing and care and maintenance layers. Returns mapped status, commodity group and coordinates. Excludes tenements, production volumes and real-time activity."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Geoscience Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://services.ga.gov.au/gis/rest/services/AustralianOperatingMines/MapServer"
  thecolab.allowed_domains: "services.ga.gov.au,creativecommons.org,doi.org"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian operating mines map

Query [Geoscience Australia's mine map](https://services.ga.gov.au/gis/rest/services/AustralianOperatingMines/MapServer)
using Python 3 and the standard library.

```bash
python3 skills/au-operating-mines/scripts/cli.py --name Blackwater --status operating
python3 skills/au-operating-mines/scripts/cli.py --state NT --status developing --json
python3 skills/au-operating-mines/scripts/cli.py --status care --bbox 150,-34,150.3,-33 --format geojson
```

- Defaults to all sites across three layers. Use a case-insensitive name fragment, state or territory code (including IOT) and optionally one status. Keep same-name results separate by layer and object ID.
- `operating`, `developing` and `care` select the mapped classifications. Developing includes projects with a positive feasibility study, development started or approvals received. Care and maintenance is a distinct category.
- Use `--bbox minLon,minLat,maxLon,maxLat` for local point containment in WGS84 including edges. For a negative first number use `--bbox=-180,-90,180,90`. Use `--json` for records or `--format geojson` for a FeatureCollection.
- Always state the map edition year, citation, service URL, UTC retrieval time, any skipped rows and the exact commodity group. Group labels may list several elements. The map cannot establish current activity, production, boundaries or tenure. See [coverage notes](references/source-notes.md).

© Commonwealth of Australia (Geoscience Australia), Australian Operating Mines Map.
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Results are selected and reformatted with service-projected coordinates. The trimmed fixture derives from the [2025 map](https://doi.org/10.26186/150821).
