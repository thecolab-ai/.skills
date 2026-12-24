# Source notes

- Primary owner: State of Queensland (Department of Education)
- Primary source: https://spatial-gis.information.qld.gov.au/arcgis/rest/services/Society/SchoolsAndSchoolCatchments/MapServer
- Data licence: CC BY 4.0
- Declared outbound hosts: spatial-gis.information.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use SchoolsAndSchoolCatchments MapServer layers 1, 2 and 3. Check layer
identity and geometry before querying the IDs for a WGS84 intersection.
Compare the complete set with the GeoJSON features from the same spatial
filter (outSR 4326). Reject transfer limits, duplicates, inconsistent dates
or malformed rings. No paging beyond the 50-polygon bound. Retrieval
metadata links to the layer without embedding the requested coordinates.

Queensland Government Statistician’s Office generates the catchment maps
for the Department of Education. The catalogue lists annual updates.
Use data_currency, not the copyright year. The fixture retains one primary
feature from the State of Queensland with the reporting contact trimmed,
under https://creativecommons.org/licenses/by/4.0/ .

Invalid level or location, no coverage or oversized query exits 2.
Missing time zone data exits 3, blocked or limited access 4, network
failure 5 and changed or incomplete responses 6.
