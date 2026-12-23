# Snapshot interpretation

- Authentication: none
- Last verified: 2026-12-23
- Declared hosts: www.livetraffic.com and opendata.transport.nsw.gov.au

The [incident](https://www.livetraffic.com/traffic/hazards/incident.json)
and [roadwork](https://www.livetraffic.com/traffic/hazards/roadwork.json)
files are separate unpaged GeoJSON collections. Each points to the Transport
for NSW dataset in its rights block. The CLI checks that link without
contacting the Open Data Hub. Each lookup fetches one layer without caching.

`latest_data` is the collection's `lastPublished`. Individual `lastUpdated`
values can be much older for continuing events. The CLI rejects snapshots
older than 15 minutes or more than one minute ahead of the local clock.
These are client checks. The files give no independent total or guaranteed
refresh interval. `paging_complete` means the one file was read in full.
`feed_count` includes ended entries and `ended_excluded` counts them before
local filtering.

Published start/end instants bound a planned event. End times marked hidden
are omitted. Periods may cross midnight. Use the original strings and keep
the network flag as published. Free-text advice, routing, polylines, speed
limits and other hazard layers are outside this extract.

Exit 2 covers invalid searches and no matches, 4 blocked or rate-limited,
5 unavailable, and 6 malformed, incomplete or stale snapshots. JSON errors
include the source and attempt time and preserve Retry-After when supplied.
