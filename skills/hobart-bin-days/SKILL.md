---
name: hobart-bin-days
description: "Check City of Hobart bin collection dates in Tasmania, Australia by map point. Read garbage, recycling and green waste (FOGO) schedules, week numbers and past or Christmas exceptions. No property eligibility or live collection status."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Hobart time zone and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.place: "hobart"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "City of Hobart"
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
  thecolab.source_url: "https://services1.arcgis.com/NHqdsnvwfSTg42I8/arcgis/rest/services/Waste_Collection_Service/FeatureServer"
  thecolab.allowed_domains: "services1.arcgis.com,www.hobartcity.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hobart bin days

Use the City of Hobart waste collection map. Run in this directory.

```bash
python3 scripts/cli.py --point 147.316,-42.855
python3 scripts/cli.py --point 147.32,-42.89 --json
```

- Provide a map point in WGS84 decimal degrees, longitude first. The
  point is sent to ArcGIS. Use a point within the property. Roads can
  touch several zones. Keep every match and report missing layers as
  unknown. Identify each match by layer and `zone_id` (the map object
  ID within that layer). The map cannot establish property eligibility.
- `total_count` and `layer_matches` include unreadable zones. Report
  `returned`, `skipped_count` and `skip_reasons` when coverage is partial.
  A skipped zone has an unknown schedule.
- Report each service separately. The council calls the third layer
  Green Waste. Week numbers are the map's labels for alternating
  collections. No week number is provided for garbage.
- Include both dates with past, today or future labels in Australia/Hobart
  local time (AEST or AEDT). The first date can be past. No inference
  about whether a collection occurred or further dates beyond the pair.
  Cite map URL, layer edit times and UTC retrieval time.
- Always preserve exceptions. Disregard map dates on Christmas Day.
  The [council notice](https://www.hobartcity.com.au/Services/Waste-and-recycling/When-is-my-bin-collected)
  checked 23 December 2026 UTC moves Friday 25 December collections
  to Saturday 26 December. It omits the year. This dated warning only
  appears for 2026. Recheck the page for changes and other years.

City of Hobart [Waste Collection Service](https://www.arcgis.com/home/item.html?id=586f7600873f4293bf992604ec4be36d),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the
City. Map data filtered and reformatted. The separate [website terms](https://www.hobartcity.com.au/Council/About-Council/Governance-and-transparency/Website-disclaimer)
grant personal use of council website material. No notice text bundled.
The map host's robots.txt returned HTTP 403. See `references/source-notes.md`.
