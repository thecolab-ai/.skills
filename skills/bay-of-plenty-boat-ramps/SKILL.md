---
name: bay-of-plenty-boat-ramps
description: "Find mapped boat and waka ramps across the Bay of Plenty, New Zealand, including the Rotorua lakes, Whakatāne and Tauranga Harbour. Check ramp type, closed or private labels, grade, construction material and council notes by place or map area. No access, tide, navigation or safety decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "bay-of-plenty"
  thecolab.category: "transport"
  thecolab.source_owner: "Bay of Plenty Regional Council"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://services1.arcgis.com/TWsoAGve3wb3oFHK/arcgis/rest/services/BoatRamp/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bay Of Plenty Boat Ramps

Look up individual points on Bay of Plenty Regional Council’s
[regional ramp map](https://experience.arcgis.com/experience/8a3e4f1e669c46cfbfc1546aa7d7f523/).
Includes inland lakes and coastal sites. No ski lanes, tide times, fees,
bylaw interpretation or live condition checks.

```bash
python3 scripts/cli.py --place Thornton
python3 scripts/cli.py --place "Pio's Beach" --json
python3 scripts/cli.py --bbox 176.34,-38.18,176.35,-38.17 --format geojson
```

Omit filters for all points. Place matches a substring of Location or
Locality ignoring case and macrons. This matches the council labels only.
Unnamed records are counted and can be retrieved by area. Multiple ramps
can share a name. The optional WGS84 bounding box tests point containment
locally, including edges, in west, south, east, north order in decimal
degrees. Both filters apply when combined.

Preserve RampType, grade, material and Comment together, including private
and closed labels and any “No Ramp” value. Null means unknown. A mapped
point does not establish access, opening, navigability or safety.
Report layer edit time (Pacific/Auckland) and retrieval time (UTC).
Individual observation dates are unknown and entries may be stale.

Use `--json` or `--format json` for JSON, including errors. JSON uses `results` with the source features and `meta` with counts,
warnings and provenance. GeoJSON returns a FeatureCollection with the
same metadata. See [source notes](references/source-notes.md).

[Boat Ramps](https://www.arcgis.com/home/item.html?id=dc74ed9482bb45f297bed110e1f5dbba)
© Bay of Plenty Regional Council, [CC BY-ND 4.0](https://creativecommons.org/licenses/by-nd/4.0/).
Credit the council and link the licence. Commercial sharing is permitted
in unadapted form only. Do not distribute adaptations. The data licence
is separate from the code licence.
