---
name: sydney-bicycle-counts
description: "Look up cyclist counts by intersection, site or map area for a March or October City of Sydney, Australia survey. Includes the six individual peak hours and published survey total. No full-day, daily average or live counts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "sydney"
  thecolab.category: "transport"
  thecolab.source_owner: "City of Sydney"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://services1.arcgis.com/cNVyNtjGVZybOQWZ/arcgis/rest/services/Twice_Yearly_Bicycle_Count_Data/FeatureServer/0"
  thecolab.allowed_domains: "services1.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Sydney bicycle intersection surveys

From the skill folder, select a survey month in March or October. Coverage
starts in March 2010 and excludes March 2018. Sites vary between surveys.

```bash
python3 scripts/cli.py --survey 2026-10 --street Castlereagh
python3 scripts/cli.py --survey 2018-10 --site 25 --json
python3 scripts/cli.py --survey 2026-03 --bbox 151.2086,-33.8783,151.2087,-33.8782 --format geojson
```

With no site filter, return all verified sites in that survey. Street is a
case-insensitive substring of the intersection label. Apply all supplied
filters together locally. A WGS84 box includes points on its edges.
Use west,south,east,north in degrees. GeoJSON points use longitude, latitude.

Report the month, site, six hourly cyclist counts and published peak total.
Counts cover one day from 06:00 to 09:00 and 16:00 to 19:00 Sydney time
(AEST or AEDT). The exact day is unknown. A missing site means unknown.
These are neither daily averages nor counts of unique people. Locations
are from the current map. Historical positions are unverified. Report
skipped records, UTC retrieval time and both source links.

Credit City of Sydney [bicycle count data](https://www.arcgis.com/home/item.html?id=5e3b0001a1a4402486d1fb76bb8b290c)
and [sites](https://www.arcgis.com/home/item.html?id=f192364cc40f45e3959717b8cbaf8c6c),
both [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The
fixture trims records. Results join and rename fields and use WGS84.
See [source notes](references/source-notes.md).
