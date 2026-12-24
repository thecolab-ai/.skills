---
name: au-offshore-titles
description: "Look up Australia's offshore petroleum and greenhouse gas titles in the NOPTA map by title number, basin or bounding box. Returns permit or licence status, holders, dates, area and NEATS links. Excludes onshore titles and legal or access advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "public-data"
  thecolab.source_owner: "National Offshore Petroleum Titles Administrator"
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
  thecolab.source_url: "https://gis.spatial.nopta.gov.au/gis/rest/services/Public/Titles_and_Permits/FeatureServer/0"
  thecolab.allowed_domains: "gis.spatial.nopta.gov.au,public.neats.nopta.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian offshore titles

Read the [NOPTA titles and permits map](https://www.nopta.gov.au/maps-and-public-data/spatial-data).

```sh
python3 scripts/cli.py --title VIC/L11
python3 scripts/cli.py --basin Gippsland --json
python3 scripts/cli.py --bbox 114.65,-20.93,114.7,-20.89 --format geojson
```

With no filters this reads the national layer. Combine exact title numbers
(include punctuation) and partial basin names, both case insensitive and
filtered locally. The server selects polygons intersecting the WGS84 box
west,south,east,north in degrees and returns their full boundaries.
JSON includes geometry and GeoJSON puts each title in a feature.

Report status verbatim with the mapped dates and NEATS link. A past expiry
can appear alongside Active or Pending Application. Dates use the UTC
calendar. A null date means no usable date supplied. The map gives no
update timestamp. Check NEATS separately for legal currency and conditions.
Area is the published square kilometres. Titleholders are one source string.

Read meta for retrieval time, latest grant or renewal among matches,
candidate and result totals, paging_complete, partial and skipped IDs.
Missing basin names limit basin searches. Unknown fields are listed per
record. Exit 2 means invalid input or no match, 4 blocked, 5 unavailable,
6 unverifiable source. Treat failures as unknown coverage.

© Commonwealth of Australia (Department of Industry) 2026, NOPTA spatial
data. [Website terms](https://www.nopta.gov.au/copyright) specify CC BY
4.0 except third-party material, logos, trademarks, the Commonwealth Coat
of Arms and material marked otherwise. No separate layer licence shown.
Fields selected and renamed, dates converted and fixture polygons shortened.

See [source notes](references/source-notes.md) for field and paging checks.
