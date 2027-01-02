---
name: au-domestic-air-traffic
description: "Look up Australian domestic airline passenger trips, aircraft trips, seats and load factors by month for published city pairs or the national industry. BITRE historical data only. No live flight status, fares, punctuality, carrier breakdown or international routes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Bureau of Infrastructure and Transport Research Economics (BITRE)"
  thecolab.source_type: "official"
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
  thecolab.source_url: "https://data.gov.au/data/dataset/domestic-airlines-top-routes-and-totals"
  thecolab.allowed_domains: "data.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian domestic airline traffic

Use `scripts/cli.py` for one historical reporting month in
[BITRE's domestic airline series](https://data.gov.au/data/dataset/domestic-airlines-top-routes-and-totals).
Use `routes` for selected city pairs or `national` for the published industry
total. The routes cover only part of the network.

```bash
python3 skills/au-domestic-air-traffic/scripts/cli.py routes --month 2026-07 --city Sydney --other-city Melbourne
python3 skills/au-domestic-air-traffic/scripts/cli.py national --month 2026-07 --json
```

- With `routes`, omit both cities for all listed pairs or use just `--city`
  for one endpoint. Names are exact ignoring case and can be in either
  order. The source does not split travel by direction.
- Report passenger trips, aircraft trips, seats, passenger load factor
  (percent), revenue passenger kilometres, available seat kilometres
  and, for routes, great-circle distance (km). Keep the published values.
- Keep each row's warnings. Historical data includes zeros of uncertain
  meaning, load factors over 100% and repeated rows. Identical route
  observations are shown once with their `source_rows` count. Missing
  routes mean unknown traffic.
- Use the reporting month without timezone conversion. `meta.latest_data`
  is the last month in this CSV, which may lag by months. Report the row
  month, UTC retrieval time and `meta.attribution`. `total` counts all
  matching results in one unpaged file.
- Exit 2 means invalid input or no match, 4 blocked or rate limited, 5
  network failure and 6 changed or incomplete source data.

The [catalogue](https://data.gov.au/data/dataset/domestic-airlines-top-routes-and-totals)
specifies [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
The [site terms](https://data.gov.au/about#terms-of-use) require lawful use
and attribution without implying endorsement. Retain the supplied credit
and indicate any changes. See [source notes](references/source-notes.md).
