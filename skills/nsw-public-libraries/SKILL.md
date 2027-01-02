---
name: nsw-public-libraries
description: "Look up public library branches on the NSW.net map for New South Wales, Australia by name, service, town, postcode or area. Includes addresses and related library links. No opening hours, books or unpinned locations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "State Library of NSW via NSW.net"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.nswnet.net/libraries-list"
  thecolab.allowed_domains: "www.nswnet.net"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW public library map

Find library branches in the [NSW.net directory map](https://www.nswnet.net/libraries-list).
Run from this skill folder.

```bash
python3 scripts/cli.py --search 'Newcastle City Library'
python3 scripts/cli.py --search 3564 --json
python3 scripts/cli.py --bbox 151.20,-33.91,151.21,-33.90 --format geojson
```

- Search for a case-insensitive substring in a name, street address,
  locality or related library service. You can combine a street and town
  (`15 Laman Street, Newcastle`) or add a postcode (`Lavington NSW 2641`,
  `Green Square Library 2017`). Numeric searches match a four-digit
  postcode exactly. Supply a search, a map box or both.
- Coordinates are approximate WGS84 decimal degrees. Map boxes include
  their edges and use west,south,east,north. GeoJSON returns point features.
- Report the branch address, related service and directory link. Keep
  cross-border addresses as printed. The directory cannot confirm current
  opening, accessibility, stock or service availability.
- Include the URL, page modification time (zone unspecified) and UTC
  retrieval time. Individual entries are undated. Counts cover every
  verified matching pin in one map, excluding any unpinned locations or
  separate service listings. If partial, report the count and names of
  skipped pins. See `references/source-notes.md` for completeness checks.

Credit the State Library of NSW via NSW.net and note filtering and
field selection. Its [copyright page](https://www.sl.nsw.gov.au/copyright)
states CC BY 4.0 for Library-created content unless otherwise indicated.
Third-party material may require permission. No separate map licence
was identified.
