---
name: northland-transfer-stations
description: "Look up Northland Waste transfer station and recycling centre addresses, coordinates, opening hours, holiday schedules, listed materials and charges across Northland and Warkworth, New Zealand. Excludes real-time operating status and collection days."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Northland Waste"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://northlandwaste.co.nz/help-and-contact/transferstations"
  thecolab.allowed_domains: "northlandwaste.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northland Waste transfer stations

Run from the skill folder. Search the [Northland Waste directory](https://northlandwaste.co.nz/help-and-contact/transferstations)
by part of a name or address, ignoring case and macrons. Omit the query
to list all sites. Use the exact returned `slug` for opening hours and published material tables. A
station's URL can use a different place name from its title.

```bash
python3 scripts/cli.py stations Russell --json
python3 scripts/cli.py stations --bbox 174.1,-35.28,174.14,-35.25 --format geojson
python3 scripts/cli.py hours russell --json
python3 scripts/cli.py hours russell-wharf
```

- The directory covers this operator's listings only. It includes Re:Sort
  sites, community recycling centres and seasonal pop-ups. Location alone
  does not establish what a facility accepts.
- `--bbox` filters locally by inclusive WGS84 point containment in west,
  south, east, north order. GeoJSON uses longitude then latitude.
  `meta.total` counts matches and `directory_total` counts listings checked.
- When `meta.partial` is true, report `skipped_count` and the slugs in
  `skipped_stations`. These listings lack a verifiable name, address or
  point. Searches and hours can only cover verified stations. A missing
  match in a partial directory is unknown.
- Quote each weekly table with its period and any notes. Times are local
  to Pacific/Auckland (NZST or NZDT). Keep holiday hours separate. A missing
  holiday or season is unknown. A null holiday list means no separate
  holiday schedule was found.
- Keep `other_hours` separate from the station schedule. For example, the
  second-hand store can be closed while the station is open.
  `skipped_sections` lists headings outside the parsed tables.
- For `hours`, keep `materials` in order with category, item, printed detail,
  preamble and notes. A null item preserves a continuation such as a minimum
  charge. Include restrictions. An omitted item or table gives no evidence
  of acceptance or cost. Never calculate charges.
- Report `skipped_detail_count` and `skipped_details` for unreadable times
  or material tables separately from skipped directory stations.
- These pages are undated. `latest_data` is null, retrieval is UTC and
  current operation is unknown. Never infer a year or open-now status.
  Preserve the source link and warnings. Excludes collection calendars and emergency closures.

© Northland Waste Ltd. Its [terms and conditions](https://northlandwaste.co.nz/terms-and-conditions)
cover waste services. No general reuse licence for the listings was found.
The MIT licence covers the skill code. See [source notes](references/source-notes.md).

A directory without station records cannot be verified and exits 6. A filter miss on a populated list still exits 2. A miss with skipped stations exits 6.
