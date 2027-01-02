---
name: act-planned-closures
description: "Search Canberra, Australian Capital Territory planned road and footpath closures by street, suburb, local day or map box. Reads Roads ACT temporary traffic management plans, including future windows. No incidents or confirmation of current access."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport Canberra and City Services - Roads ACT"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://services1.arcgis.com/E5n4f1VY84i0xSjy/arcgis/rest/services/Road_Closures_public_view_HISTORICAL/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canberra planned road and footpath closures

Run from the skill folder. Requires Python timezone data for Australia/Sydney.

```bash
python3 scripts/cli.py road --street 'Windsor Walk'
python3 scripts/cli.py footpath --suburb Barton --street 'Sydney Avenue' --json
python3 scripts/cli.py road --bbox 149.131,-35.308,149.133,-35.307 --format geojson
```

- Select `road` or `footpath`. Omit filters for all plans in that feed.
  Match a case-insensitive substring in the closure text, including
  cross streets, or an exact source suburb. Both filters ignore
  apostrophes, spaces and underscores.
  Some plans use OTHER. A match can mention an unaffected cross street.
- Optional `--date YYYY-MM-DD` selects plan windows overlapping that
  Canberra day, excluding the end instant. Times follow AEST/AEDT.
  These broad windows may include daily breaks, exclusions and future
  works. Give the published project title (`project_title`) where available.
  Always quote the full closure text and available reason with dates.
  A null reason is unknown. Report any warnings for missing reasons and
  skipped IDs or feature positions.
  Never infer current conditions, route access or continuous closure.
- Optional WGS84 box west,south,east,north includes boundary points.
  Only plan markers are checked. They do not trace the full affected area.
- Report source, UTC retrieval time, newest matching Roads approval
  (`latest_data`), past windows and warning. Feed freshness unknown.
  JSON and GeoJSON return all matching plans. Total counts the selected
  layer before filtering. The feeds do not supply a complete history.
  See `references/source-notes.md`.

Credit Transport Canberra and City Services – Roads ACT. The
[road feed](https://www.data.act.gov.au/d/gcdw-wgd8) is
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
Share adaptations under that licence. The
[footpath feed](https://www.data.act.gov.au/d/6ivw-zizr) is
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Fields are selected, filtered and reformatted with local times and
WGS84 points. These licences also cover the respective fixture excerpts.
MIT covers the code.

The ArcGIS host refused robots.txt with HTTP 403, so its crawler rules are unknown.
