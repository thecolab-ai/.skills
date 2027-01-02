# Source notes

- Primary owner: Christchurch City Council
- Primary source: https://gis.ccc.govt.nz/server/rest/services/OpenData/Road/MapServer/10
- Data licence: CC BY 4.0
- Declared outbound hosts: gis.ccc.govt.nz, www.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

`www.arcgis.com` holds the dataset page and its licence. The tool links to it and
never requests it. Christchurch publishes no robots.txt for `gis.ccc.govt.nz` (404).

Layer `ParkingOnStreetCasual`: 1,939 kerbs on 30 December 2026, newest edit
17 December 2026. 327 are metered, 555 time restricted and 1,057 unrestricted.
324 have a rate of $5.20 an hour, one $3.00, two 0 (both unrestricted) and two
metered kerbs have none. 13 are `Temporarily unavailable`. No refresh interval is
published. Mobility, loading, bus, taxi and motorcycle parks are in another layer.

- `--address` asks the council's Street Address layer
  (`OpenData/Property/FeatureServer/3`, CC BY 4.0) for that number and street.
- Place filters run at the source and take any kerb that touches the area.
  `distance_m` is to the nearest part of the kerb, worked out here.
- The source lists matching IDs first and each record must then arrive. Paging is
  not used: with a map filter this server cuts the page before it applies the exact
  distance, so 36 of 46 kerbs came back in a test.
- `centre_latitude` and `centre_longitude` are the middle of the kerb line's box.
- Edit times are epoch milliseconds shown in Pacific/Auckland. Unusable values
  become null and are listed in `source_errors`.

Exit codes: 2 input, 4 blocked, 5 unavailable, 6 changed or unusable reply.
