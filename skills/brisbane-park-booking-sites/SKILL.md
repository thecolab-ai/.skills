---
name: brisbane-park-booking-sites
description: "Find designated event and wedding sites in Brisbane City Council parks, Queensland, Australia by suburb, park or site. Check access, power, shade, toilets and marquee flags. Dataset capacity only. No bookings, availability, fees or permission decisions."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/park-designated-sites-for-bookings"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au,www.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane park booking sites

Read Brisbane City Council’s [designated park sites dataset](https://data.brisbane.qld.gov.au/explore/dataset/park-designated-sites-for-bookings/).
Run in the skill directory with Python 3.10+ and internet access.

```bash
python3 scripts/cli.py --name "city skyline"
python3 scripts/cli.py --suburb Pallara --json
python3 scripts/cli.py --bbox 153.03,-27.48,153.04,-27.47 --format geojson
```

Search by part of the site or park name or exact suburb, ignoring case.
Filters combine with AND. Omit them to read all sites. A bounding box
uses local inclusive point containment in WGS84 longitude then latitude
(minimum pair, maximum pair). For a negative first coordinate, use
`--bbox=-180,-90,180,90`. Points do not establish the boundaries of a site.

- Quote the site and park together. Keep active, permission and access
  flags distinct. Give power type, distances to amenities and surface as
  recorded. Do not promise availability, entry, approval or exclusive use.
- Quote capacity in people only as a **dataset value**. Include `meta.scope`.
  The [Kangaroo Point page](https://www.brisbane.qld.gov.au/parks-and-recreation/parks-and-greenspaces/find-park-facilities-and-locations/kangaroo-point-parks)
  and dataset have disagreed on the Open Air Amphitheatre. Confirm current
  capacity and conditions with Council. This tool cannot book sites.
- Give the source, processing and retrieval times (UTC). Brisbane uses
  AEST all year. Catalogue edits can be more recent than site data.
- JSON gives `results` and `meta`. GeoJSON gives point features and the
  same metadata. If `partial`, name skipped sites and unknown fields. Null
  means unknown. Exit 2 means invalid input or no match, 4 blocked or rate
  limited, 5 fetch failure, 6 unverifiable data.

[robots.txt](https://data.brisbane.qld.gov.au/robots.txt) disallows automated
access to this path. Check that your use is allowed.

© Brisbane City Council 2026. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
with exceptions for branding, trademarks, third parties and material marked
otherwise. Retain the notice, link the licence and credit Council. Fields
are selected, renamed and filtered. See [council terms](https://www.brisbane.qld.gov.au/about-council/governance-and-strategy/privacy-and-legal)
and [source notes](references/source-notes.md).
