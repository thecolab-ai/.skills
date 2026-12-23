# Source notes

- Primary owner: Bay of Plenty Regional Council Toi Moana
- Primary source: https://www.baybus.co.nz/alerts
- Data licence: © Bay of Plenty Regional Council Toi Moana. Personal, informational and non-commercial use only. Third-party rights excluded.
- Declared outbound hosts: www.baybus.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public alerts app reads [servicealerts](https://www.baybus.co.nz/api/v1/gtfs-rt/servicealerts) and [routes](https://www.baybus.co.nz/api/v1/gtfs/routes). Both are unpaged. Join by route_id. The alerts page is a JavaScript shell. Its banner alone omits many alerts. The separate GTFS timetable download licence is not assumed to cover alerts.

`meta.latest_data` is the feed header timestamp. The route directory supplies labels without a feed date. A period includes its start and excludes its end. Multiple intervals are preserved. Phase and route filters select notices locally. `meta.total_alerts` includes ended notices, and `matches` counts notices after filters. The 15-minute warning threshold is a skill precaution. Baybus gives no guaranteed refresh interval here.

An unknown route is invalid input (2). Blocked or rate-limited access gives 4 with Retry-After when supplied. Outages give 5. Empty feeds, partial updates, missing or unmapped route IDs, unsupported periods and schema changes fail closed (6). The fixture retains the wire format with synthetic notices and route names.
