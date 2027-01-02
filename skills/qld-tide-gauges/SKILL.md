---
name: qld-tide-gauges
description: "Check current tide gauge observations, same-time tidal predictions and residuals at Queensland coastal sites in Australia. Includes the latest reporting interval and latest measured level when available. Excludes tide tables, navigation and flood advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Queensland Government"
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
  thecolab.source_url: "https://apps.des.qld.gov.au/data-sets/storm-tides/stdtide-7dayopdata.csv"
  thecolab.allowed_domains: "apps.des.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland coastal tide gauges

Run from the skill folder. List all sites in the current download first
or match an exact CSV identifier, ignoring case.

```bash
python3 scripts/cli.py latest
python3 scripts/cli.py latest --site bundaberg --json
```

- Report the site, timestamp and all available quantities together. Times
  are Queensland AEST (UTC+10 all year). Retrieval time is UTC.
- `latest_interval` is the newest ten-minute row. It can contain a prediction
  without an observation. `last_measurement` is the last row with a measured
  water level, or null if none occurs in the file. Always give its own time.
  The residual comes directly from the same row. Null means unknown.
- The CLI interprets heights as metres following the state's
  [tide monitoring explanation](https://www.qld.gov.au/environment/coasts-waterways/beach/storm/storm-explained).
  The CSV omits the vertical datum. Keep this qualification with the values.
  Do not convert heights, compare absolute levels across gauges or use for
  navigation. This lookup gives no future high or low tide times.
- `measurement_stale` flags a last observation older than two hours. Cite
  stale readings only as historical. The CLI rejects files issued over two
  hours ago. These are client thresholds.
- [Coastal Data System tide data](https://www.data.qld.gov.au/dataset/coastal-data-system-tide-data)
  © State of Queensland, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  The CLI selects rows, adds offsets and represents missing values as null.
  Fixtures are trimmed. For named AI crawlers including GPTBot and ClaudeBot,
  robots.txt disallows automated access to this path; check that your use is allowed.

See [source notes](references/source-notes.md) for parsing and tests.
