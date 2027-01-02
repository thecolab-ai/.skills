---
name: mitcham-bin-days
description: "Find a City of Mitcham, South Australia bin day by map point. Read the council’s recurring domestic, recycling and green waste labels, commercial waste entry and hard rubbish information. No holiday changes, date calculations or property eligibility."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.place: "mitcham"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "City of Mitcham"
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
  thecolab.source_url: "https://services6.arcgis.com/UphqjK3yJGEvvlyt/arcgis/rest/services/Waste_Collection_Areas/FeatureServer/0"
  thecolab.allowed_domains: "services6.arcgis.com,www.arcgis.com,www.mitchamcouncil.sa.gov.au"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# City of Mitcham bin days

Use this folder with Python 3.10+ and network access.

```bash
python3 scripts/cli.py --point 138.611 -34.977
python3 scripts/cli.py --point 138.617 -35.035 --json
```

Supply longitude then latitude in WGS84 decimal degrees. The skill
downloads [Council collection areas](https://www.arcgis.com/home/item.html?id=0944b2e653704dddb92e22f91d0afbde)
and tests the point locally. No user coordinates go to the server.

Report the domestic day, recycling and green waste labels as printed,
matches out of total areas, skipped IDs and unknown fields. Include
the layer link, UTC edit and retrieval times. Report every candidate
when ambiguous. Boundary points may disagree with the online map.
No match leaves service unknown.

For hard rubbish, quote the council's `hard_rubbish` note and include
`hard_rubbish_link` when available. Report `commercial_waste` as printed.
Neither field establishes a collection booking or property eligibility.

Use Adelaide local time including daylight saving. Week 1 and Week 2
are map labels. They cannot establish a collection date. Check
[Council calendars and holiday exceptions](https://www.mitchamcouncil.sa.gov.au/our-services/bins%2C-waste-and-recycling/about-your-bins)
separately. Christmas and other changes are outside this lookup.
The calendar page can refuse automated access.

Credit City of Mitcham. The [layer item](https://www.arcgis.com/home/item.html?id=0fa42d0a4fd743ea95b39b1288fdeb1e)
lists no open licence or specific reuse terms. Check permission for
reuse. See [source notes](references/source-notes.md).

Mitcham’s robots.txt asks for 20 seconds between council requests and excludes search pages. This lookup uses ArcGIS, which refused robots.txt (403).
