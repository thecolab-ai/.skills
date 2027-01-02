---
name: nz-library-directory
description: "Search Public Libraries of New Zealand’s national map by name, address or bounding box. Returns library locations and branch page links including mobile library directory entries. No hours, mobile routes, catalogue holdings or confirmation of current locations."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "Public Libraries of New Zealand"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://loveyourlibrary.org.nz/find-your-local-library"
  thecolab.allowed_domains: "loveyourlibrary.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ library directory

Find mapped entries in the national [Love Your Library directory](https://loveyourlibrary.org.nz/find-your-local-library).
Run from this skill directory.

```bash
python3 scripts/cli.py --find Oamaru
python3 scripts/cli.py --find Edgecumbe --json
python3 scripts/cli.py --bbox 174.070,-39.058,174.073,-39.056 --format geojson
```

- Search names and published addresses by substring, ignoring case, macrons,
  quote marks and dash variants. A spaced ampersand also matches “and”.
  Address strings vary in detail. A suburb search may miss local branches.
  Omit filters to return every mapped entry. Use `nz-libraries` for supported
  book catalogue and opening hours queries.
- `--bbox` uses west, south, east, north in WGS84 decimal degrees and includes
  points on the edge. Both filters apply locally after map and sitemap checks.
  GeoJSON returns a FeatureCollection with longitude before latitude. Keep
  listings that share coordinates separate. A mobile library pin gives no
  information on routes, current position or stop times.
- Cite Public Libraries of New Zealand, the directory, each selected branch
  link, page modification times and UTC retrieval time. `latest_data` describes
  the directory page. `page_modified` belongs to an individual branch page.
  Both are sitemap timestamps with UTC offsets. Neither establishes when
  addresses or coordinates were checked. Current locations and access unknown.
- JSON `meta.total` counts matches and `directory_total` counts published entries.
  Include the optional `directions_link` for the published pin when useful.
  Report `meta.skipped_count` and `meta.skipped` for a partial directory.
  An empty map, unmatched filters or inconsistent lists produce errors. Never assume
  that an unlisted library is closed. See [source notes](references/source-notes.md).

[Terms of use](https://loveyourlibrary.org.nz/public/terms-of-use) reserve all
rights to PLNZ and/or its suppliers. Use only material intentionally made
available. Avoid impairing or overburdening the site. No open licence was
identified. Check permission for redistribution or commercial use.
