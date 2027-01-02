---
name: brisbane-swimming-pools
description: "Find Brisbane City Council swimming pools in Queensland, Australia by name, address, facility or map box. Read seasonal hours, holiday exceptions, disability access and parking. Does not verify current opening, admission prices, lane availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "brisbane"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Brisbane City Council"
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
  thecolab.source_url: "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/swimming-pools"
  thecolab.allowed_domains: "data.brisbane.qld.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Brisbane swimming pools

Run from the skill folder. No filters returns all listings together.
Keep the full opening hours field, including the season, holiday
exceptions, special hours for individual pools and closure notes.

```bash
python3 scripts/cli.py --search Chermside
python3 scripts/cli.py --facility 'water play' --disability-parking --json
python3 scripts/cli.py --facility indoor --facility '50 metre' --json
python3 scripts/cli.py --accessible --bbox 153,-27.5,153.05,-27.43 --format geojson
```

- `--search` matches names and addresses, including suburbs and common
  abbreviations (Mt, Rd, St). `--facility` searches the facilities text
  and accepts lengths such as 50m or 50 metres. Repeat it to require
  every phrase at the venue. Features can refer to different pools.
  Both searches ignore case, accents, quotes and dash styles.
  Retain the council wording, especially for seasonal restrictions.
- `--accessible` selects disability access marked Yes.
  `--disability-parking` independently selects on-site disability parking
  marked Yes. Neither field gives details of equipment or availability.
  Missing fields are unknown and cannot match filters. Report any partial
  results with the warning naming skipped pools or unknown fields.
- `--bbox minLon,minLat,maxLon,maxLat` tests WGS84 points in decimal
  degrees. All filters apply together. GeoJSON returns Points.
- Times use Brisbane AEST (UTC+10 year round). This directory can list
  summer hours only. Do not extrapolate to winter or infer opening now.
  Admission, lane availability and temporary changes are unknown.

[Swimming Pool locations](https://data.brisbane.qld.gov.au/explore/dataset/swimming-pools/),
© Brisbane City Council 2026, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit the council and include the update date and any overdue warning. This skill filters and
reformats the council data.
robots.txt disallows automated access to this path; check that your use is allowed.

See `references/source-notes.md` for completeness and freshness. Run
`scripts/test_contract.py` offline and `scripts/smoke_test.py` for one live check.

A verified empty pool inventory exits 0 with `results: []`. Unreadable data still exits 6.
