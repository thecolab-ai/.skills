# City of Hobart waste collection map

- Authentication: none
- Last verified: 2026-12-23
- Primary source: https://services1.arcgis.com/NHqdsnvwfSTg42I8/arcgis/rest/services/Waste_Collection_Service/FeatureServer
- Council holiday reference (link only): https://www.hobartcity.com.au/Services/Waste-and-recycling/When-is-my-bin-collected

One layer metadata request and one point intersection per service.
The CLI checks service names and IDs, feature IDs, transfer-limit flags,
date order and weekdays. No independent match count is provided.
The latest layer edit across all three layers supplies latest_data in UTC.
Reject future edits and forward dates over 35 days ahead. Warn about
edits older than 14 days or forward dates in the past. Dates are epoch milliseconds converted
to Hobart dates. The calendar link and holiday warning are reference
information. Only map data is fetched live.

Fixture contains selected attributes for three Friday zones from the
20 December 2026 map update, City of Hobart, CC BY 4.0. Exit codes
0 for an unmapped point, 2 invalid point, 3 missing time zone, 4 blocked or limited,
5 other network error, 6 changed or incomplete map response.

Hobart’s robots.txt excludes selected council pages, while the separate map service refused robots.txt with HTTP 403.
