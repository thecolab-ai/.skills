# Source notes

- Primary owner: NSW Department of Planning, Housing and Infrastructure
- Primary source: https://mapprod3.environment.nsw.gov.au/arcgis/rest/services/Planning/EPI_Primary_Planning_Layers/MapServer/2
- Data licence: Creative Commons Attribution (version unspecified)
- Declared outbound hosts: mapprod3.environment.nsw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [NSW catalogue](https://data.nsw.gov.au/data/dataset/environment-planning-instrument-local-environmental-plan-land-zoning)
links the EPI Primary Planning Layers ArcGIS service and lists Creative
Commons Attribution. The fixture retains one mixed use polygon from
layer 2. Updates vary by area. Check the source's CURRENCY_DATE for
each polygon, even if a different polygon is more recent.

Require the expected layer and LZN map type. Check all polygon IDs before
returning selected fields or full geometry. Missing IDs can be reported
as null in an unmapped area. A blocked request, invalid currency date,
transfer limit or changed set of IDs gives an error. Missing publication
and commencement dates remain null.
