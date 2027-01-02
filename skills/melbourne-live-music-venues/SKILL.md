---
name: melbourne-live-music-venues
description: "Find live music venues and spaces by name, address, venue type or map area in the City of Melbourne, Victoria, Australia. Returns the council directory snapshot, locations and listed websites. Excludes gig schedules, current trading status and wider metropolitan coverage."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "melbourne"
  thecolab.category: "events-arts-and-media"
  thecolab.source_owner: "City of Melbourne"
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
  thecolab.source_url: "https://data.melbourne.vic.gov.au/explore/dataset/live-music-venues/"
  thecolab.allowed_domains: "data.melbourne.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne Live Music Venues

Search the City of Melbourne directory from this folder. It includes spaces
that present music as well as dedicated venues. Coverage is the municipality.
Current operations, upcoming gigs and website validity remain unknown.

```bash
python3 scripts/cli.py --search 'Town Hall' --json
python3 scripts/cli.py --type Library --json
python3 scripts/cli.py --bbox 144.966,-37.815,144.967,-37.814 --format geojson
```

- Omit filters for the full listing. Filters combine. Search matches part
  of the name or street address. Type is the full published space type.
  Both ignore case. Search also ignores accents, apostrophes and dash style. Null type or website means unknown.
- The bounding box uses min longitude, min latitude, max longitude, max
  latitude in WGS84 decimal degrees. Local filtering includes points on
  the boundary. GeoJSON returns a Point per venue in longitude, latitude order.
- Include venue name, address, type, listed website, source URL, directory
  modification time (`latest_data`) and UTC retrieval time. Locations are
  directory points. They do not identify entrances.
- Report `returned` out of `total` rows. If `partial`, give `skipped_count`
  and one-based `skipped_positions`, flag any `over_two_years_old` warning
  and mention `unknown_types` excluded from type searches. No match leaves
  venue status unknown.

Credit [City of Melbourne, Live Music Venues](https://data.melbourne.vic.gov.au/explore/dataset/live-music-venues/),
selected and reformatted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[robots.txt](https://data.melbourne.vic.gov.au/robots.txt) disallows automated
access to this path (`/api/`). Check that your use is allowed.
See [source notes](references/source-notes.md) for coverage and errors.
