---
name: au-airports
description: "Find Australian airports, airfields and heliports by code, name, state or bounding box. Returns OurAirports IATA and ICAO codes, listed type, scheduled-service flag, elevation and map point. No navigation, live status or flight times."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "OurAirports"
  thecolab.source_type: "community"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://ourairports.com/countries/AU/"
  thecolab.allowed_domains: "ourairports.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian airport directory

Use [OurAirports Australia](https://ourairports.com/countries/AU/) for
community directory lookups. Unsuitable for navigation or flight planning.

```bash
python3 skills/au-airports/scripts/cli.py --code SYD
python3 skills/au-airports/scripts/cli.py --state TAS --scheduled --json
python3 skills/au-airports/scripts/cli.py --bbox 144.78,-37.76,144.88,-37.63 --format geojson
```

- Supply at least one filter. Combine `--code` (exact identifier, IATA,
  ICAO, GPS or local code), `--name` (part of a name, served municipality or directory keyword),
  `--state` (abbreviation, or XX for unassigned), `--scheduled` or `--bbox`.
  Name and code searches ignore case, accents, quotes and dash style.
  Keywords can include old names or codes. Keep them distinct from current codes.
  Codes may overlap. Preserve each code type.
- Coordinates are longitude, latitude in decimal degrees, assumed WGS84.
  Boxes are west,south,east,north and include boundary points, filtered
  locally. Elevation is feet above mean sea level. Blank fields are unknown.
- The [CSV](https://ourairports.com/countries/AU/airports.csv) includes
  closed sites. The airline service flag may be outdated. A municipality
  can be served from outside its boundaries. No access confirmation.
- Report source, UTC retrieval and individual record update times.
  `meta.latest_data` is the newest edit among readable records.
  One unpaged download, country count checked. `total` is all matches.
  `--limit` returns the first 20 by default (1–200) in source order.
  Report truncation and any skipped rows from `meta.warning`.
  The country count includes skips. A miss with skipped rows exits 6.
  A miss on a populated, fully readable directory or invalid input exits 2, blocked
  or rate limited 4, network failure 5 and inconsistent data 6.

[OurAirports downloads](https://ourairports.com/data/) release the data
to the Public Domain with no guarantee of accuracy or fitness for use.
See [source notes](references/source-notes.md).

A header-only export with a matching zero country count exits 0. Coverage remains unknown. A count mismatch exits 6.
