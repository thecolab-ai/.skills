---
name: melbourne-venue-capacity
description: "Look up Melbourne, Australia venue capacity by trading name, address, CLUE area or map box and census year. Returns historical indoor or outdoor dining seats and separate pub or bar patron counts. No current occupancy, bookings or licence limits."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Melbourne time zone data and network access for live data"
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
  thecolab.source_url: "https://data.melbourne.vic.gov.au/explore/dataset/cafes-and-restaurants-with-seating-capacity/"
  thecolab.allowed_domains: "data.melbourne.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Melbourne venue capacity

The [portal robots.txt](https://data.melbourne.vic.gov.au/robots.txt) disallows automated access to the API paths used here (`User-agent: *`, `Disallow: /api/`). Check that your use is allowed.

Look up one annual City of Melbourne Census of Land Use and Employment
(CLUE) table from this folder. Use a published year from 2002 onwards.

```bash
python3 scripts/cli.py seats 2025 --search "Riverland Bar"
python3 scripts/cli.py patrons 2025 --search Riverland --json
python3 scripts/cli.py seats 2025 --seating outdoor --bbox 144.9688,-37.8188,144.9691,-37.8185 --format geojson
```

- [Dining seats](https://data.melbourne.vic.gov.au/explore/dataset/cafes-and-restaurants-with-seating-capacity/)
  have separate indoor and outdoor rows, including establishments beyond
  cafés and restaurants. Optionally select `--seating indoor` or `outdoor`.
- [Bar, tavern and pub capacity](https://data.melbourne.vic.gov.au/explore/dataset/bars-and-pubs-with-patron-capacity/)
  counts patrons. **Keep the measures separate.** A property can contain
  several businesses. Historical capacity does not establish a current
  licence limit, trading status, availability or occupancy.
- Both tables take `--json`, a case-insensitive trading name or business
  address substring (`--search`) and an exact CLUE small area (`--area`,
  case insensitive). Search also ignores accents, apostrophes and dash style. Omit filters for the full selected year.
- Coordinates are WGS84 longitude then latitude. Use `--bbox` with
  west,south,east,north degrees. Without a box, missing coordinates
  remain null, including null geometry in GeoJSON.
- Report source, UTC retrieval time, census year (`latest_data`), returned
  versus total rows and any skipped rows or unknown counts. A missing
  count or seating type cannot be treated as zero.

Credit City of Melbourne, CLUE, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The CLI filters and reformats records. See [source notes](references/source-notes.md).
