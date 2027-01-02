---
name: nz-school-bus-routes
description: "Find New Zealand Ministry daily school bus routes by school name or route code. Returns AM, PM or AM/PM labels and published schools, head school, region and distance for each route. No individual stops, times, live operation or eligibility advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "education"
  thecolab.source_owner: "Ministry of Education"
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
  thecolab.source_url: "https://services9.arcgis.com/ygJ1AFEQ1sNGJz4H/arcgis/rest/services/ST_All_Bus_Routes_Nov21Update_view/FeatureServer/42"
  thecolab.allowed_domains: "services9.arcgis.com, moenz.maps.arcgis.com"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand school bus routes

Look up published daily school bus routes by school, or see schools listed for a particular Ministry route code.

```bash
python3 scripts/cli.py --school 'Kaitaia College'
python3 scripts/cli.py --route D080215 --json
python3 scripts/cli.py --school College --page 2 --json
```

Choose one filter. School text matches anywhere in the published list, ignoring case and macrons. Check the full label for similarly named schools. Route codes match exactly, ignoring case, quotes, spaces and dashes. One result is one code and direction label. AM, PM and AM/PM are distinct. A code can have separate rows for morning and afternoon. The schools field preserves the publisher's list, which does not establish stop order.

Read `head_school`, `region` and `total_km` as layer fields. Distance covers that route label and can differ by direction. Individual trip length is unknown. Null fields are unknown. If `meta.partial`, report `skipped_count` and `skipped`. Match totals cover readable labels only.

Follow `meta.next_page` until null. Pages hold 20 matches in source object order. Each call reads a fresh directory, so edits can shift pages. JSON includes the layer URL, map link, UTC layer data edit time, UTC retrieval time, listed row count, total matches and paging state. The edit time applies to the whole layer. The information can be outdated even after a recent edit.

The [Ministry guidance](https://www.education.govt.nz/education-professionals/schools-year-0-13/school-transport/school-bus-route-changes/school-bus-route-maps) links to the [route map](https://moenz.maps.arcgis.com/apps/dashboards/9f200f5c371a47feaf68941dc2637b22). Current operation, individual stops, times and eligibility are unknown. Confirm details with the school. This lookup omits geometry and gives no travel directions.

Exit 2 means invalid input or no match on a populated layer or a page past the end, 4 blocked or limited, 5 network failure, 6 changed or incomplete data. Never infer absence of transport from an error.

© Ministry of Education. The [Ministry copyright notice](https://www.education.govt.nz/copyright) specifies CC BY-NC 4.0 for covered material, with exclusions. This lookup filters and reformats labels. No separate layer licence was evident. Check that reuse is permitted, particularly for commercial use. Robots rules could not be verified.

See [source notes](references/source-notes.md) for the layer, checks and date field.

A zero route count with an empty layer page returns an empty list with exit 0. Coverage remains unknown.
