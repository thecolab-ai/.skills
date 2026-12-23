# Source notes

- Primary owner: SA Country Fire Service
- Primary source: https://data.eso.sa.gov.au/prod/cfs/criimson/fireDangerRating.xml
- Data licence: CC BY 4.0 for covered CFS content
- Declared outbound hosts: data.eso.sa.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The CFS forecast footer describes routine updates by 5 pm daily during the
fire season. The CLI preserves the offset of `updated` in `meta.latest_data`,
even when it differs from the forecast periods. Each period is a local day
from midnight to midnight, end exclusive. The UTC instants must agree with
both local boundaries including daylight saving changes.

A single active XML product must include all 15 districts with matching
four or five day horizons starting today. `feed_total` counts district-day
rows in the full document. `returned` counts matches on the requested date.
The reader rejects inactive feeds, updates older than 25 hours or more than
five minutes ahead, and malformed values, before filtering anything.

JSON uses `meta` and `results`. Errors exit 2 for input, 3 for missing zone
data, 4 for blocks or throttling, 5 for unavailable and 6 for stale, inactive
or invalid data. On error the fire ban and rating are unknown.
