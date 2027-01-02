---
name: vic-public-transport-performance
description: "Read Victoria, Australia monthly public transport performance by line or route. Find Melbourne train, V/Line, tram and bus punctuality, published reliability and train cancellation figures. No live service status or predictions."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "vic"
  thecolab.category: "transport"
  thecolab.source_owner: "Victorian Department of Transport and Planning"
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
  thecolab.source_url: "https://opendata.transport.vic.gov.au/dataset/public-transport-operational-performance"
  thecolab.allowed_domains: "opendata.transport.vic.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Victoria public transport performance

Run from the skill folder using Python 3.10+ and the repository library.

```bash
python3 scripts/cli.py train --line "Glen Waverley"
python3 scripts/cli.py vline --line Geelong --month 2026-11 --json
python3 scripts/cli.py tram --line 96 --json
python3 scripts/cli.py bus --line 901 --json
```

Omit `--line` for all published rows that month. Names and route numbers
match exactly ignoring case. Preserve separate bus operator rows.
The default month is the latest published **for that mode**. Check
`meta.month` before comparing results. Months are local to Australia/Melbourne.
Repeat any warnings and give the month, mode, line, operator if present,
source link and retrieval time.

- Train and V/Line figures include timetable delivery, on-time performance
  at destination and cancellations. V/Line here covers regional trains.
- Tram results cover the MR5 contract from December 2024. The counts
  describe monitoring points. Bus results include journey monitoring and
  punctuality events. Neither kind of count is a passenger total.
- Keep the original metric labels. Percentages use a 0–100 scale and
  `#` indicates counts. Null values listed in `unknown` are unavailable.
  Do not assume the same definitions or thresholds across modes.

Credit the Victorian Department of Transport and Planning. The
[operational performance data](https://opendata.transport.vic.gov.au/dataset/public-transport-operational-performance)
and trimmed CSV fixtures are used under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The CLI filters
and reformats the published figures. See [source notes](references/source-notes.md).
