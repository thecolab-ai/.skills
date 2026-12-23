---
name: nz-wineries
description: "Search New Zealand Winegrowers’ winery directory by wine region, name and listed visitor facilities. Check a winery profile for its cellar door address. A region match alone does not locate a tasting room. No opening status, bookings or prices."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "food-and-fuel"
  thecolab.source_owner: "New Zealand Winegrowers"
  thecolab.source_type: "mixed"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.nzwine.com/en/winery-directory/"
  thecolab.allowed_domains: "www.nzwine.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ winery directory

Search one [NZ Winegrowers directory](https://www.nzwine.com/en/winery-directory/)
region. Keep the region **filter** distinct from a venue's physical address.
A winery may grow grapes in several regions and offer tastings elsewhere.
Use the returned slug to look up the profile before reporting a location.

Run from this skill folder with Python 3 and no login.

```bash
python3 scripts/cli.py list waitaki-valley --facility restaurant
python3 scripts/cli.py list marlborough --name Yealands --json
python3 scripts/cli.py profile river-t-estate-wines --json
```

- Regions are `northland`, `auckland`, `waikato-bay-of-plenty`, `gisborne`,
  `hawkes-bay`, `wairarapa`, `marlborough`, `nelson`, `north-canterbury`,
  `central-otago`, `waitaki-valley` and `other`.
- Optional `--facility` takes one of `cellar-door`, `restaurant`,
  `accommodation` or `experiences`. Optional `--name` matches a substring
  ignoring case and macrons. Both filters apply to the full regional list.
- Report only the icons listed. An empty list means no labels shown.
  A null address is unknown. A partial street address can be all the
  publisher provides. Never fill gaps from the search region.
- The listings have no update date. Quote the source URL and retrieval
  time (UTC). No current hours, booking availability or endorsement is implied.

[New Zealand Winegrowers' legal disclaimer](https://www.nzwine.com/en/legal-disclaimer/)
disclaims responsibility for accuracy, currency, completeness and third-party
views. Listings do not imply endorsement. The site carries a copyright notice.
No open reuse licence found. See [source notes](references/source-notes.md).
