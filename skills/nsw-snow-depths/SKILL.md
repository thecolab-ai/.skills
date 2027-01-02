---
name: nsw-snow-depths
description: "Look up measured NSW Snowy Mountains snow depth by year and snow course in Australia for personal use. Covers Snowy Hydro records at Spencers Creek, Deep Creek and Three Mile Dam from 1954 where reported. No resort conditions, snowfall totals or forecasts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Snowy Hydro Limited"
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
  thecolab.source_url: "https://www.snowyhydro.com.au/generation/live-data/snow-depths/"
  thecolab.allowed_domains: "www.snowyhydro.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Snowy Mountains snow depth

For personal use on one computer only. © Snowy Hydro Limited. All rights
reserved. Keep copyright notices. The [website terms](https://www.snowyhydro.com.au/corporate-policies/website-terms-of-use/)
restrict copying, redistribution, embedding, derivatives and commercial use
without prior written consent except as permitted by law. No affiliation
or endorsement. Do not republish the returned records.

Run from the skill folder. Select a year from 1954 to the current NSW year.
Optionally match Deep Creek, Spencers Creek or Three Mile Dam by exact name,
ignoring case.

```sh
python3 scripts/cli.py --year 2025
python3 scripts/cli.py --year 1954 --course "Spencers Creek" --json
```

Return the [Snowy Hydro](https://www.snowyhydro.com.au/generation/live-data/snow-depths/)
measurement date, course, depth in centimetres, source quality code and
UTC retrieval time. These are historical observations even when selecting
this year. The source supplies timestamps without a time zone. Keep its
calendar dates unchanged. Australia/Sydney (AEST or AEDT) defines today's
date for validation. Never use these readings as current conditions.
Sampling is irregular and coverage varies by year. A reported zero is
distinct from a day without a measurement.

JSON gives `results` in date order and `meta` with `source_url`, `latest_data`
(last returned date), `retrieved_at`, `year_observations`, `returned` and
`courses_without_reports`. One response covers the selected year.
`paging_complete` does not mean every day or site has a reading.

Exit 2 means invalid input, 4 blocked or limited, 5 network failure, 6
missing or unexpected data. See [source notes](references/source-notes.md).
