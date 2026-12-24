# Source notes

- Primary owner: Queensland Government, QWildlife
- Primary source: https://spatial-gis.information.qld.gov.au/arcgis/rest/services/QWise/CrocodileSightingsPublicView/FeatureServer/0
- Data licence: © State of Queensland (Department of Environment and Science) 2022. See source notes for reuse limits.
- Declared outbound hosts: spatial-gis.information.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public web map uses QWise CrocodileSightingsPublicView FeatureServer
layer 0. Query its count and six displayed fields, requesting WGS84 map
points. Reject transfer limits, duplicates, unknown schemas, missing
positions, future times or count mismatches. The layer maximum is 2000.
Cases can change between requests. The layer uses UTC epoch milliseconds.
Only structured observation labels are returned. Free text is omitted.

On verification the layer returned 150 cases. The app describes activity
in the last 30 days and declared problem crocodiles. The date of the
observation can be much earlier. The layer supplies no overall update
time. Checked sightings 231226COO5, 231226CNS1 and 181226CNS1 using
a separate ID query. The fixture retains public field definitions and
status labels with synthetic IDs and points. No personal data or
free-form descriptions are bundled.
