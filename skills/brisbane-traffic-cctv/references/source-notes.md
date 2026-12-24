# Council register

[Brisbane City Council dataset](https://data.brisbane.qld.gov.au/explore/dataset/traffic-cctv-cameras/information/)

- Authentication: none
- Last verified: 2026-12-23

The [dataset metadata](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/traffic-cctv-cameras)
supplies the publisher, licence, record count and daily update schedule.
`latest_data` is the council's `last-updated-custom` calendar date.
`overdue` becomes true after the end of `update-due-custom` in Brisbane
(AEST, UTC+10 year-round). Neither date describes an individual camera check.

The [JSON export](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/traffic-cctv-cameras/exports/json)
is a single unpaged array. A count mismatch fails the lookup. A full download
(`export_complete`) can still contain unreadable locations or duplicate keys.
All occurrences of ambiguous keys are excluded. Skips cover the whole register
before filtering. Coordinates come from `geolocation`, suburbs from the
council's coordinate-based assignment.

The fixture trims the metadata and export to five records and adjusts the
count. © Brisbane City Council 2026, based on Australian Bureau of Statistics
data, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Brisbane City Council’s data portal disallows automated access to /api/ in robots.txt, including these requests. Check permission before use.
