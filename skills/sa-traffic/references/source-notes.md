# Source notes

- Authentication: none
- Last verified: 2026-12-23

The Department for Infrastructure and Transport's
[open data catalogue](https://data.sa.gov.au/data/dataset/roadworks-and-incidents-real-time-information)
lists the [Traffic SA layer](https://maps.sa.gov.au/arcgis/rest/services/DPTIExtTransport/TrafficSAOpenData/MapServer/0)
under CC BY 4.0. The sample trims two Adelaide features to the queried
fields. Blank values become null. Preserve the display dates and lane
labels rather than interpreting the ACTIVE flag or numeric date fields.
There is no snapshot date to assign to latest_data.

Two sequential read-only /query requests count and fetch up to 1000
records before local point filtering. A count mismatch, duplicate IDs,
transfer limit or missing column fails with exit 6. The service can
refresh between calls, so matching counts cannot prove a common snapshot.
Narrow a broad query by name. Exit 2 covers invalid filters and no match.
A refusal or rate limit exits 4 and network failures exit 5.
