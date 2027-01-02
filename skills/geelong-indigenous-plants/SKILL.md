---
name: geelong-indigenous-plants
description: "Search the City of Greater Geelong indigenous plant list in Victoria, Australia by name, type, local zone, place, habitat or nursery. Returns mature dimensions and council nursery and special-order labels. No planting advice, permissions, prices or stock checks."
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
  thecolab.source_url: "https://www.geelongdataexchange.com.au/explore/dataset/indigenous-plant-database/"
  thecolab.allowed_domains: "www.geelongdataexchange.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Geelong indigenous plants

Use the [City of Greater Geelong plant database](https://www.geelongdataexchange.com.au/explore/dataset/indigenous-plant-database/).
Run in this skill directory.

```bash
python3 scripts/cli.py --name 'Sweet Wattle'
python3 scripts/cli.py --zone 'Moolap Plains' --trait 'Frog habitat' --limit 2 --json
python3 scripts/cli.py --nursery 'Wild Places' --name 'Marsh Saltbush'
python3 scripts/cli.py --type Shrub --zone 'Moolap Plains'
python3 scripts/cli.py --place 'Nature strip zone C' --json
```

- Combine any filters. Names match parts of botanical or common names.
  Nursery searches match within either nursery list. Zone, trait and place
  match exact tags. Type matches the main category only. Filters ignore
  case, accents and quotes, and treat dashes as spaces.
- Report the council's metre fields alongside `height_x_width_as_listed`
  when present. Keep both if they disagree. Preserve the separate
  `category_plant_type_detail` and `place_to_plant` labels. Include the plant
  zone and characteristic labels. Keep nursery names and special orders
  separate, even when they overlap or differ in spelling. Null means
  unknown. Never infer stock, give planting advice or claim permission.
- Quote the source, council data processing time and retrieval time in
  UTC. Individual records are undated. Results run in botanical name
  order. Use `--limit` (1–50, default 10) and the returned `next_offset`
  with `--offset` until null. Report the total verified match count.
  If `skipped_count` is positive, include the `skipped` names. These
  omissions are counted across the export before filtering.

Credit City of Greater Geelong. The dataset metadata supplies no licence.
The [portal terms](https://www.geelongdataexchange.com.au/terms/terms-and-conditions/)
were undefined at verification. Check permission for reuse. Images and
descriptions are excluded. robots.txt disallows automated access to this path; check that your use is allowed.
See `references/source-notes.md`.

A zero catalogue count and empty export together give an empty success (exit 0). A filter miss in a populated export still exits 2.
