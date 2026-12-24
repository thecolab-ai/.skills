# VicTraffic query

- Authentication: none
- Last verified: 2026-12-23

The [public map](https://traffic.transport.vic.gov.au/) uses the [disruptions query](https://api.traffic.transport.vic.gov.au/disruptions/query) with expanded records. One anonymous GET requests either an exact ID or ten suggestions. On 23 December 2026 broad searches stopped at ten with no continuation. A null next token alone cannot establish completeness. An unexpected continuation, duplicate or wrong ID fails closed. An unreadable search item is counted by ID or position. No usable matches gives an error.

Use data.status checked against the outer status. The separate at field can read Current even for resolved items. HTML formatting in descriptions is removed. Empty end dates such as those in incident records become unknown. latest_data is the newest provider update (data.updated) among the displayed rows. Feed processing time may be much later. Refresh cadence is unknown. No caching. A 24-hour age flag gives context for older notices and makes no claim about validity. Coordinates are the source's representative location in longitude, latitude order.

JSON errors include provenance. Exit 2 means invalid input or no match, 4 blocked or rate limited, 5 network failure and 6 changed or unusable data. Fixtures use the observed structure with invented values because third-party rights are unclear.

The API returned HTTP 403 and the map returned HTTP 404 for robots.txt, so crawl rules are unknown.
