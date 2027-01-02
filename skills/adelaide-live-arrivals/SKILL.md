---
name: adelaide-live-arrivals
description: "Read live Adelaide Metro arrival predictions by GTFS stop ID or route in South Australia, with feed and trip update times. Covers reported stops only. No departure confirmation, full schedule or journey planning."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "sa"
  thecolab.place: "adelaide"
  thecolab.category: "transport"
  thecolab.source_owner: "Adelaide Metro – Department for Infrastructure and Transport, South Australia"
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
  thecolab.source_url: "https://gtfs.adelaidemetro.com.au/v1/realtime/trip_updates/debug"
  thecolab.allowed_domains: "gtfs.adelaidemetro.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Adelaide Metro arrival predictions

From the skill folder, use Python 3.10+, Adelaide time zone data and the repository library.

```bash
python3 scripts/cli.py --stop-id 6665 --json
python3 scripts/cli.py --route GLNELG --json
```

- Supply a GTFS stop ID, route ID or both. Use the `stop_id` from
  `sa-adelaide-metro`. Check the specific platform or stop. A printed
  stop code may identify something else. Route matching is exact,
  ignoring case. Omit `--json` for text.
- Give the source, retrieval and feed times, trip update time, route,
  stop and **predicted arrival** with its calendar date. Local times are
  Australia/Adelaide (ACST or ACDT). The trip service date can differ.
  `arrival_epoch` is in Unix seconds. Direction IDs are route-specific.
- Only future arrival updates present at retrieval are returned, including
  terminal stops. Counts refer to stop updates across the feed and those
  matching the filters. A prediction cannot confirm boarding, a departure,
  a delay, a cancellation or a complete timetable. The service may change.
  Missing or stale data leaves arrivals unknown. Do not reuse a snapshot.
- The feed refreshes about once a minute. Avoid repeated queries within
  that period. A snapshot with no future arrivals for any trip
  exits 6, even overnight. The feed does not say whether services have
  stopped or predictions are missing, so service is unknown.
- Feed and trip updates must be at most 90 seconds old with up to five
  seconds of forward clock skew. Arrivals must follow both feed and local time. Report `meta.skipped_count` and the affected entity IDs
  and reasons in `meta.skipped` for partial results. Totals exclude those
  updates. An unusable feed is an error. If no arrival matches and a skipped
  update could be for the requested stop or route, exit 6: the answer is
  unknown. No match in a fully read feed exits 2. Report `arrival_conflict` on
  predictions whose times contradict adjacent stops. Their timing is unreliable.

Credit Adelaide Metro – Department for Infrastructure and Transport, South Australia.
[Data SA](https://data.sa.gov.au/data/dataset/adelaide-metro-real-time-passenger-information)
lists [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The
[developer information](https://www.adelaidemetro.com.au/developer-info)
excludes the piping shrike emblem, images and trademarked material.
The CLI and trimmed fixture filter and reformat feed data. The feed
host returned HTTP 403 for robots.txt so directives could not be verified.
See [source notes](references/source-notes.md).
