---
name: nz-bowls-clubs
description: "Find New Zealand lawn bowls clubs by name, suburb, town, street or Bowls NZ centre. Returns published addresses, map points and links to club pages. No membership, opening hours or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Bowls New Zealand"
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
  thecolab.source_url: "https://www.bowlsnewzealand.co.nz/play-bowls/find-a-club"
  thecolab.allowed_domains: "www.bowlsnewzealand.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bowls New Zealand club finder

Use the [club directory](https://www.bowlsnewzealand.co.nz/play-bowls/find-a-club)
for personal, non-commercial lookups. [Section 13](https://www.bowlsnewzealand.co.nz/privacy-policy)
allows personal non-commercial downloads or printing. Reproduction or
distribution requires prior written permission from Bowls New Zealand.

```bash
python3 skills/nz-bowls-clubs/scripts/cli.py --address Snells
python3 skills/nz-bowls-clubs/scripts/cli.py --centre Southland --name Wyndham --json
python3 skills/nz-bowls-clubs/scripts/cli.py --bbox 174.68,-36.88,174.72,-36.84 --format geojson
```

Combine optional `--name`, `--address` and `--centre` filters. They match
substrings ignoring case, accents, quotes and dash styles. Point, Mount and
Road also match Pt, Mt and Rd with or without a full stop. Addresses are
literal listings, so a town search can miss a club that only lists its
suburb. A filter miss on a populated list is an error. Without filters,
the command returns all verified listings.

Each call reads the entire paged directory. The output includes club name,
address, regional centre, map coordinates and the Bowls NZ club link.
Use `--bbox minLon,minLat,maxLon,maxLat` for local point containment
including the boundary. Use `--format geojson` for a FeatureCollection
in WGS84 longitude, latitude order. Missing points are null and are
skipped when filtering by box. Map accuracy is unknown.

Report `skipped_count` and `skipped` for unreadable cards or missing
points excluded by the box filter. These may hide a match. JSON metadata
reports page URLs, listed and matching counts, site publication time
(`latest_data`) and retrieval time in UTC. Coverage and individual update dates
are unknown even when paging completes. Do not infer a club is still open.
See [source notes](references/source-notes.md).
