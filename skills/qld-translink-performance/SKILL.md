---
name: qld-translink-performance
description: "Read monthly Queensland Translink passenger trips by mode in South East Queensland and the rest of the state, plus Citytrain, bus and tram punctuality and available reliability figures. No live running or forecasts."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "transport"
  thecolab.source_owner: "Translink, Queensland Department of Transport and Main Roads"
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
  thecolab.source_url: "https://www.data.qld.gov.au/dataset/translink-monthly-performance-data"
  thecolab.allowed_domains: "www.data.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland Translink monthly performance

Run from the skill folder with Python 3.10+ and the repository library.
Each command reads one complete CSV.

```bash
python3 scripts/cli.py seq --mode Bus
python3 scripts/cli.py regional --mode "Regional Ferry" --json
python3 scripts/cli.py train --month 2026-09 --json
python3 scripts/cli.py train-reliability
python3 scripts/cli.py tram --json
python3 scripts/cli.py bus --json
```

- `seq` and `regional` give **passenger trips** in South East Queensland
  and the rest of the state respectively. Omit the mode filter to list
  all reported modes or match a full label ignoring case. Regional
  includes subsidised coach, rail and air services.
- The other commands return the published **proportions from 0 to 1**
  as decimal strings. Keep the labels with the numbers. Citytrain
  punctuality covers combined peaks. Train reliability covers services
  without cancellation. SEQ bus punctuality is overall. Tram measures
  are arrivals at advertised times and delivery of all scheduled stops.
- Specify a month in Queensland AEST (UTC+10 all year) or take that file's
  last reporting month (`latest_data`). Report the selected month, source
  URL, units and UTC retrieval time. Flag a file more than two months
  behind as possibly stale. Compare only matching months and measures.
  Missing periods are unknown. No real-time status or older archive search.
- Counts refer to rows in the selected month. A tram row has two measures.
  There is no paging.

Credit the State of Queensland (Department of Transport and Main Roads).
The [Translink dataset](https://www.data.qld.gov.au/dataset/translink-monthly-performance-data)
is licensed under [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
The CLI and trimmed fixtures select and reformat rows. See [source notes](references/source-notes.md).

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.
