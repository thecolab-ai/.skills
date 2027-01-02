---
name: qld-go-card-retailers
description: "Find go card retailers listed by Translink for buying, top-ups, refunds and expiry changes in a small South East Queensland map area. No account access, transactions, stock, hours or go explore card support."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "transport"
  thecolab.source_owner: "Translink, Queensland Department of Transport and Main Roads"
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
  thecolab.source_url: "https://app.translink.com.au/tickets-and-fares/go-card/locations"
  thecolab.allowed_domains: "app.translink.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South East Queensland go card retailers

[robots.txt](https://app.translink.com.au/robots.txt) disallows automated
access to this path. Check that your use is allowed. The command sends the
box and service to Translink. Use public map areas, never a private address.
Run from this folder with Python 3.10+ and the repository library.

```bash
python3 scripts/cli.py refund --bbox 153.023,-27.471,153.029,-27.466
python3 scripts/cli.py top-up --bbox 153.023,-27.471,153.029,-27.466 --format geojson
python3 scripts/cli.py expiry --bbox 153.023,-27.471,153.029,-27.466 --json
```

- Choose `buy`, `top-up`, `refund` or `expiry` (change expiry date) for
  go card only. The [public finder](https://app.translink.com.au/tickets-and-fares/go-card/locations)
  filters by service and point containment upstream. The CLI checks
  every returned point against the box, including boundaries.
- Supply WGS84 west,south,east,north in decimal degrees, longitude first,
  up to ten decimal places. The CLI limits each side to 0.1 degrees to
  keep the request local. GeoJSON returns Points with original records
  as properties. `--format json` and `--json` return records and metadata.
- Report **partial coverage** every time. The finder gives no revision
  timestamp, overall total or paging information. Return the number
  listed, full names, addresses, service labels, source URL and UTC
  retrieval time. Queensland uses AEST (UTC+10) year-round. An empty
  list exits 6, as the finder gives no count or message to confirm it. Say
  retailers there are unknown, not that there are none. Never infer hours, eligibility, stock or current service.
- [Translink copyright](https://app.translink.com.au/legal/copyright)
  allows unaltered State of Queensland material for personal non-commercial
  or internal organisational use. Other reproduction or commercial reuse
  requires written permission subject to the Copyright Act 1968. Third-party
  rights apply to maps and fare systems. No open licence assumed.

See [source notes](references/source-notes.md).
