# Source notes

- Primary owner: Christchurch City Council
- Primary source: https://gis.ccc.govt.nz/server/rest/services/OpenData/Communication/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: gis.ccc.govt.nz, www.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

`www.arcgis.com` holds the dataset page and its licence. The tool links to it and
never requests it. Christchurch publishes no robots.txt for `gis.ccc.govt.nz` (404).

The layer had 502,136 reports from May 2015 on 30 December 2026. New ones carry a
load time on the hour. Used columns: `ReportDateNZST` (`reported`), `IncidentType`,
`ReportID` and the row key `drvSnapSendSolveID`. Never requested: `ReportAddress`,
`Notes`, `Latitude`, `Longitude`, the six image links and the shape.

- Dates are epoch milliseconds, true UTC, shown in Pacific/Auckland. Date literals
  in a query are read as New Zealand time. Dates inside the service's statistics
  come back 12 or 13 hours out (tested 30 December 2026), so `counts` gives none.
- `--address` asks the council's Street Address layer
  (`OpenData/Property/FeatureServer/3`, CC BY 4.0) for that number and street.
- Radius and box filters run at the source, on the report's own point.
- With a place, the source lists every matching ID first and each record must then
  arrive. Paging is not used with a map filter: this server cuts the page before
  it applies the exact distance, so pages lose records silently (tested). Over
  10,000 matches is an error that asks for a smaller area or period. Without a
  place, pages are ordered by time and checked against the source's count.
- `counts` fails if its types do not add up to the source's count.
- A report dated in the future is unreadable: it is left out, counted and named.

Exit codes: 2 input, 4 blocked, 5 unavailable, 6 changed or unusable reply.
Test records are real, trimmed to type, time and number.
