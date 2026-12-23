# Source notes

- Primary owner: Queensland Department of Natural Resources and Mines, Manufacturing and Regional and Rural Development
- Primary source: https://spatial-gis.information.qld.gov.au/arcgis/rest/services/GeoscientificInformation/Boreholes/MapServer
- Data licence: © State of Queensland (Department of Natural Resources and Mines, Manufacturing and Regional and Rural Development) 2026. CC BY 4.0.
- Declared outbound hosts: spatial-gis.information.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Read Boreholes layers 1 (CSG) and 8 (Petroleum). The other layers
include overlapping subsets and are excluded. Object IDs identify features
within a layer. Use bore_no as the published well ID. Match every batch
of up to 100 GeoJSON points to the object IDs from the same spatial and
attribute query. A missing page, transfer limit or changed membership
fails the query. A corrupt well is named in skipped, while an invalid
optional measurement is null and flagged. Total is before skips.

Use the map geometry in WGS84, which can differ from the GDA94 text
columns. Decode ArcGIS epoch milliseconds as Queensland calendar dates.
latest_data is the latest reported rig release among returned wells.
A proposed well may have no date, depth or result. Keep literal UNKNOWN
values and the operator recorded by the map. Present ownership is unknown.

The fixture contains three Broadmeadow wells and Amoolee 1 from the
public API. Run scripts/test_contract.py offline and scripts/smoke_test.py
for a live query. scripts/provenance.py handles WGS84 bounds and envelopes.
