# Source notes

- Primary owner: Transport for NSW
- Primary source: https://transportnsw.info/travel-info/ways-to-get-around/drive/parking/transport-parkride-car-parks
- Data licence: Transport for NSW copyright. Personal trip planning only.
- Declared outbound hosts: transportnsw.info
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read the public Park&Ride widget via GET to /api/graphql. The getLocations
operation returns one unpaged list of pnrLocations. Match name or suburb
locally. The page displays remaining spaces from spots minus occupancy.
messageDate is the individual reading time, interpreted in Australia/Sydney
when the source omits an offset. Withhold counts if ambiguous at a clock change.

The [website terms](https://transportnsw.info/about-us/terms-conditions-of-using-this-site)
restrict reuse. The fixture mirrors the selected fields with fictional names,
locations, IDs and readings. No website data is redistributed.
