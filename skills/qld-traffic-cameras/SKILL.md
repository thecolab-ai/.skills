---
name: qld-traffic-cameras
description: "Find Queensland, Australia traffic webcams by road, suburb, postcode, region or map box. Return camera links, source view labels and direction fields. Excludes enforcement cameras, image analysis and live congestion estimates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "transport"
  thecolab.source_owner: "QLD Traffic"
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
  thecolab.source_url: "https://queensland.opendatasoft.com/explore/dataset/live-traffic-cameras-gold-coast/"
  thecolab.allowed_domains: "queensland.opendatasoft.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland traffic webcams

Run from the skill folder. These are links to road views. The skill does
not fetch images, determine whether cameras work or interpret conditions.

```bash
python3 scripts/cli.py --search "Bruce Highway" --limit 2
python3 scripts/cli.py --search Bundall --postcode 4217 --json
python3 scripts/cli.py --region "South Coast" --bbox 153.35,-28.1,153.5,-28 --limit 1 --format geojson
```

- Combine a substring of the source view or place title (`--search`), exact
  region and four-digit postcode. Names ignore case. The directory includes
  multiple Queensland regions despite the Gold Coast dataset identifier.
- Return the view label, direction field and image link (`href`) together.
  Report disagreements between the two labels. Image capture time is
  unknown. `latest_data` is the directory processing time. Dates are UTC.
  Queensland local time is AEST (UTC+10 year-round).
- The CLI checks a single export against the catalogue and filters locally.
  Report total matches and truncation. Results sort by numeric camera ID.
  Limit defaults to 20 (1–500). JSON contains meta and results.
- `--bbox minLon,minLat,maxLon,maxLat` uses inclusive point containment.
  GeoJSON returns a FeatureCollection in longitude, latitude degrees.
  The source geometry names GDA2020. Treat the portal's decimal points as
  approximate WGS84 positions for display, unsuitable for precise surveying.

Credit [QLD Traffic via Queensland Open Data](https://queensland.opendatasoft.com/explore/dataset/live-traffic-cameras-gold-coast/)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) for the
filtered directory. No image reuse permission is assumed. The portal's
[robots.txt](https://queensland.opendatasoft.com/robots.txt) disallows
automated access to this API path. Check that your use is allowed.
See `references/source-notes.md` for freshness and error handling.
