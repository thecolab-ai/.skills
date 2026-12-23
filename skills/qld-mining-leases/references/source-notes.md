# Source notes

- Primary owner: Queensland Department of Natural Resources and Mines, Manufacturing and Regional and Rural Development
- Primary source: https://spatial-gis.information.qld.gov.au/arcgis/rest/services/Economy/MinesPermitsCurrent/MapServer
- Data licence: © State of Queensland (Department of Natural Resources and Mines, Manufacturing and Regional and Rural Development) 2026. CC BY 4.0.
- Declared outbound hosts: spatial-gis.information.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read MinesPermitsCurrent layers 40 and 44 (ML permit application and ML
permit granted). The catalogue describes daily extraction from MyMinesOnline.
For each layer request intersecting object IDs, then WGS84 GeoJSON in
batches of 50. Require exact ID coverage. A transfer limit or changed set
fails the query. total counts matched polygons before skipping bad rows.
Invalid geometry is null and flagged even when attributes are usable.

Use the date part of ArcGIS epoch milliseconds decoded at UTC. Date fields
lack a separate time reference. Do not infer a local filing hour.
latest_data is the most recent lodgement or approval among returned rows.
Compare expiry with the current Queensland calendar date (AEST, UTC+10).
Retain the literal permit state "None" when published. Neither status nor
expiry verifies renewal. Blank approval and expiry are normal on applications.

The fixture uses actual attributes from four Mount Isa area features.
Each geometry is reduced to three vertices and closed for offline testing.
Run scripts/test_contract.py offline and scripts/smoke_test.py for a live
lookup. scripts/provenance.py handles WGS84 bounds and JSON envelopes.
