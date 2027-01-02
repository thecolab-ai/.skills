---
name: nz-earthquake-history
description: "Search GeoNet's historical New Zealand earthquake catalogue for a day or date range in Pacific/Auckland time, optionally by magnitude and bounding box. Return epicentres, depths, magnitude types, origin times and GeoJSON. Excludes non-earthquake events, felt reports, forecasts and warnings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "GeoNet"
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
  thecolab.source_url: "https://wfs.geonet.org.nz/"
  thecolab.allowed_domains: "wfs.geonet.org.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Historical NZ earthquakes

Use [GeoNet WFS](https://wfs.geonet.org.nz/) for completed New Zealand days.
Use `geonet-nz` for current quakes, a public ID lookup or felt reports.

[robots.txt](https://wfs.geonet.org.nz/robots.txt) disallows automated access
to this path. Check that your use is allowed.

```bash
python3 skills/nz-earthquake-history/scripts/cli.py 2016-11-14 --min-mag 7
python3 skills/nz-earthquake-history/scripts/cli.py 2011-02-22 --bbox 172,-44,173,-43 --min-mag 4 --json
python3 skills/nz-earthquake-history/scripts/cli.py 1855-01-23 --end 1855-01-24 --min-mag 7 --format geojson
```

- The first day and optional `--end` are inclusive Pacific/Auckland dates.
  Search 1–31 days from 1800 onwards. Before 1991, local time conversion
  requires installed Pacific/Auckland zone data. Coverage varies with era.
- `--min-mag` is inclusive and uses the catalogue magnitude as recorded.
  Keep its type. Missing depth (km) or magnitude is null.
  `--bbox` requests WGS84 epicentres inside the west,south,east,north
  limits upstream. Split boxes at the antimeridian and use `--bbox=...`
  for negative western longitudes. GeoJSON points use longitude first.
- Cite the query URL, UTC retrieval time, event IDs and origin times.
  Include evaluation status, `matches`, `excluded_by_type`, and any skipped
  rows when `partial`. Empty results only describe this catalogue query.
  A query exceeding 500 features fails. Narrow the area, dates or magnitude.
- Catalogue records can change. Do not infer damage, forecasts, local
  shaking or safety from a search. See [source notes](references/source-notes.md).

Credit GeoNet and its sponsors NHC, Earth Sciences NZ, LINZ, NEMA and MBIE.
[GeoNet data policy](https://www.geonet.org.nz/policy) and the WFS footer
state copyright Earth Sciences New Zealand under [CC BY 3.0 NZ](https://creativecommons.org/licenses/by/3.0/nz/).
The CLI selects and reformats records from the [earthquake catalogue](https://doi.org/10.21420/0S8P-TZ38).
