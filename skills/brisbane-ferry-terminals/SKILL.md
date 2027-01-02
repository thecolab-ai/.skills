---
name: brisbane-ferry-terminals
description: "Look up Brisbane, Queensland, Australia ferry terminal inspections, boarding gates, lift access, bike racks, toilets and accessible parking by name, street, suburb, stop ID or map box. Includes separate Translink vessel information. No live status or navigation."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "transport"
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/ferry-terminals"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au,translink.com.au,jp.translink.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane ferry terminal facilities

Use the [council terminal records](https://data.brisbane.qld.gov.au/explore/dataset/ferry-terminals/)
with [Translink's separate service notes](https://translink.com.au/travel-with-us/accessibility/accessible-services).
These are historical asset records. They cannot establish current accessibility,
operating status, departures or parking availability. Do not use for navigation.

```bash
python3 skills/brisbane-ferry-terminals/scripts/cli.py search 307147
python3 skills/brisbane-ferry-terminals/scripts/cli.py search Dockside --json
python3 skills/brisbane-ferry-terminals/scripts/cli.py search --bbox 153.022,-27.473,153.023,-27.472 --format geojson
```

- Search for part of a name, street or suburb ignoring case, or an exact stop ID.
  Street abbreviations work, for example `search "Queens Wharf Rd"`.
  The optional WGS84 box is inclusive west, south, east, north in degrees.
  Supply at least one filter. All readable matches are returned. When
  `partial` is true, report `skipped_count` and the rows in `skipped`.
  Use `--json` or `--format json` for JSON.
- Include both `access_notes` and the separate `meta.translink` statements.
  Terminal features cannot confirm vessel access. Translink gives no page
  date. Check the [network map](https://translink.com.au/plan-your-journey/maps)
  and preserve any limitations. [Council](https://www.brisbane.qld.gov.au/transport-and-parking/public-transport/public-transport-accessibility)
  notes that ramp gradients vary with tides.
- Keep the historical `accessibility` and `dda_compliant` labels alongside
  `access_notes`. Apollo Road is marked partially accessible despite a
  positive DDA field. `tgsi_present` records tactile ground surface indicators.
  Report emergency call points and gangway dimensions as recorded. The
  portal schema gives no unit for gangway width or length.
- Keep parking and accessible parking separate. Quote both toilet fields.
  A toilet may be on a vessel or in a nearby park. Cite the stop link,
  inspection date, dataset coverage date (`latest_data`), matched count,
  both source links and UTC retrieval. Brisbane dates use AEST (UTC+10).
- Council data © Brisbane City Council, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  Credit Council and note the selection and date formatting. [Portal terms](https://data.brisbane.qld.gov.au/terms/terms-and-conditions/)
  apply. For the council API, robots.txt disallows automated access to this path; check that your use is allowed.
- [Translink copyright](https://translink.com.au/legal/copyright) separately
  allows unaltered State of Queensland material for personal non-commercial
  or internal organisational use. Other reproduction or commercial use requires
  written permission unless permitted by law. See [source notes](references/source-notes.md).

Translink’s robots.txt excludes /search/ and /api/, outside the accessibility page used here.
