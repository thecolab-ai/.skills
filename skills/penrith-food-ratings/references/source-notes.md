# Penrith City Council

- Authentication: none
- Last verified: 2026-12-23

The public [Scores on Doors](https://www.penrithcity.nsw.gov.au/services/health-safety/food-safety/scores-on-doors)
business search uses a read-only JSON GET to
`/component/pcc_scoresondoors/?task=businesses.autocomplete&format=json`
with `search`, zero-based `start` and optional `rating`. No authentication.
The widget displays name, address components, rating and formatted inspection
date. JSON also includes creation and expiration timestamps without offsets.
Use their calendar dates and check inspection against the displayed date.
The update schedule is unknown. The 90-day age warning is a local check.

Verify the echoed offset, page limit, item count and total. Council can
reset an out-of-range start to zero. Retain readable neighbours of malformed
rows and identify skips by position. Surface blocked or unavailable data
as errors. The [disclaimer](https://www.penrithcity.nsw.gov.au/disclaimer)
restricts commercial use. Fixtures retain the response keys with synthetic
values to avoid bundling council records.
