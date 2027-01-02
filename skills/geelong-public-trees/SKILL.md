---
name: geelong-public-trees
description: "Look up street and park tree records in Greater Geelong, Victoria, Australia by tree ID, suburb, genus, common name or map area. Read species, planting year and council labels from the inventory or removal register. No live condition checks or inferred removal dates."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.place: "geelong"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "City of Greater Geelong"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.geelongdataexchange.com.au/explore/dataset/plaprodplacestreepoints_prod/"
  thecolab.allowed_domains: "www.geelongdataexchange.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Geelong public trees

Read [Trees](https://www.geelongdataexchange.com.au/explore/dataset/plaprodplacestreepoints_prod/)
or use `--removed` for [Trees removed](https://www.geelongdataexchange.com.au/explore/dataset/trees-removed/).
Run in this skill directory.

```bash
python3 scripts/cli.py --suburb Geelong --genus Eucalyptus --limit 2
python3 scripts/cli.py --common 'River Red Gum' --suburb Corio --limit 2
python3 scripts/cli.py --removed --id 207144 --json
python3 scripts/cli.py --bbox 144.37,-38.215,144.371,-38.214 --limit 2 --format geojson
```

- Combine exact suburb, genus and common name with a numeric tree ID
  and/or west,south,east,north in WGS84 decimal degrees. Coordinates
  are longitude then latitude. Boxes exclude unknown positions. Other
  queries keep records with null geometry. Text ignores case, accents,
  quote styles, dash styles and extra spaces.
- Only PARK and STREET records are included. Report the selected table,
  total records, page size and offset. Use `--limit` (1–100, default 10)
  and `--offset` from next_offset until null. If window_limited is true, only
  the first 10,000 records are accessible. Narrow by suburb or box for
  the rest. Report skipped_count and skipped names and IDs on each page.
  IDs can repeat across different trees, including within
  removal records. Never combine or deduplicate by tree ID.
- Quote the source, processing and retrieval times (UTC), published
  address, planting year, health and structure labels where available. Heights are
  inventory bands in metres. Null means unknown. For removals, keep
  the archive label and **edit year** as given. The removal date is
  unknown. Never infer current presence, safety or an inspection date.

Credit City of Greater Geelong. Trees lists CC BY 3. Trees removed gives
no licence. Check permission for reuse. Selected fields are reformatted.
robots.txt disallows automated access to this path; check that your use is allowed.
See `references/source-notes.md`.
