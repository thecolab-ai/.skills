---
name: auckland-park-and-ride
description: "Find Auckland Park and Ride and Park and Sail access, opening times, facilities and parking fees by bus station, train station or ferry wharf in New Zealand. Published conditions only. No live spaces or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "transport"
  thecolab.source_owner: "Auckland Transport"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://at.govt.nz/driving-and-parking/park-ride"
  thecolab.allowed_domains: "at.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Park and Ride

Use from this folder to read [AT's passenger information](https://at.govt.nz/driving-and-parking/park-ride).

```bash
python3 scripts/cli.py Albany --json
python3 scripts/cli.py --mode train "Sturges Road"
python3 scripts/cli.py --mode ferry Matiatia --json
python3 scripts/cli.py "West Harbour"
```

Omit the name to list all sites. A name matches part of a heading or ferry
index label, ignoring case and macrons. Optionally select `--mode bus`,
`train` or `ferry`. `meta.total` counts matches and `listed` counts all sites.

Return the site's details alongside its heading. Keep holiday, booking,
validation and vehicle exceptions. Use NZD and Pacific/Auckland time. Include
the source, UTC retrieval time and warning. AT gives no reliable update
date. The page says management has moved to Auckland Council.

- Access and occupancy today are unknown. Some sites may be planned.
  A count may be a subset. For instance, Homai has listed accessible parks
  without stating the total. Never add overlapping counts.
- Keep alternate names and contradictions visible. The ferry index calls
  West Park Marina West Harbour Marina. Bayswater mentions both ticket
  validation and an app that replaces tickets.
- Report `meta.unassigned_train_notices` separately. A paragraph about
  Hobson Bay appeared after the Manurewa list without naming a station.
  Its location and current applicability are uncertain.
- No coordinates, route planning, vacancy feed, or booking actions.
  The separate NZ ArcGIS inventory layer S0519 covers geographic lookups.
  See [source notes](references/source-notes.md).

## Use and attribution

The [AT platform terms](https://at.govt.nz/about-us/about-this-site/terms-conditions/website-mobile-app-digital-terms-of-use) limit access to personal and domestic service enquiries and authorised business with AT. The [copyright statement](https://at.govt.nz/about-us/about-this-site/terms-conditions/copyright-statement) allows a single copy for personal, non-commercial use. Reproduce information accurately, acknowledge Auckland Transport and its copyright, and avoid misleading or derogatory use. Marks require permission. See [source notes](references/source-notes.md).
