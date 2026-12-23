# ARPANSA UV observations

- Authentication: none
- Last verified: 2026-12-23

The [station feed](https://uvdata.arpansa.gov.au/xml/uvvalues.xml) is a single
XML document updated about once a minute. Locations may change. The CLI
reads the whole file, then filters locally. Counts refer to this document.
No key or pagination is required.

Use each station's `utcdatetime`. Local XML clock fields can show standard
time during daylight saving. The CLI preserves UTC minute precision in
`observed_at`. Metadata `latest_data` is the newest reported observation
among the returned rows, including stale timestamps. `retrieved_at` is the
separate UTC fetch time. A detector marked NA has no trusted value or time.
The ten-minute freshness threshold is a client safeguard.

Errors exit 2 for invalid input, 4 for blocks or rate limits, 5 for upstream
failure and 6 for malformed or inconsistent readings. JSON errors have an
empty results array and an error object, including Retry-After when supplied.
