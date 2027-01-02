---
name: gold-coast-dog-areas
description: "Look up City of Gold Coast dog exercise areas, no-dog zones and playground sections in Queensland, Australia by park name or suburb. Read time restrictions, fencing and swimming labels. Does not determine exact boundaries, permission at a point or current conditions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "gold-coast"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "City of Gold Coast"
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
  thecolab.source_url: "https://services-ap1.arcgis.com/lnVW0dLI3fvST2hd/arcgis/rest/services/Dog_Areas/FeatureServer/0"
  thecolab.allowed_domains: "services-ap1.arcgis.com,www.goldcoast.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Gold Coast dog areas

From the skill folder, give a whole suburb, part of an area name or both.
Matching ignores case, accents and apostrophes. Brackets, commas and dashes
match spaces. All readable matching sections come back together.

```bash
python3 scripts/cli.py --name 'Harry Bond'
python3 scripts/cli.py --suburb 'Biggera Waters' --json
```

- Report every matching section with its category, comments, time field
  and warnings. If partial, quote the skipped count and section identifiers.
  Multiple sections can share a park name. A park may have
  separate exercise areas, playgrounds and prohibited areas. A suburb
  filter may exclude neighbouring sections. This lookup omits geometry.
- Include the [council map and rules](https://www.goldcoast.qld.gov.au/Services/Animals-pets/Dog-exercise-areas/Dog-exercise-area-map).
  The council excludes playgrounds, including those marked PLAYGROUND IN
  DOLA. A YES swimming label can appear on such a record. Neither that
  label nor fencing indicates permission. Exact limits depend on signs
  and the mapped boundaries. Do not decide whether dogs are allowed at a
  point or a given time.
- Hours are Queensland AEST (UTC+10 all year). Keep seasonal differences
  and any construction notes as written. Blanks mean unknown, including
  blank restrictions. Layer edit and retrieval times are UTC.
- The [Dog Areas layer](https://www.arcgis.com/home/item.html?id=7430662117cb4b0abfa7f15e7c04f049)
  is from City of Gold Coast under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  Attribute the City and identify filtered, reformatted output. The general
  guidance is a dated summary of the linked council page.

See `references/source-notes.md` for completeness and freshness checks.

ArcGIS returned HTTP 403 for robots.txt, so the map host's crawler rules could not be verified.
