# Source notes

- Primary owner: City of Melbourne
- Primary source: https://data.melbourne.vic.gov.au/explore/dataset/off-street-car-parks-with-capacity-and-type/
- Data licence: CC BY 4.0
- Declared outbound hosts: data.melbourne.vic.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Explore v2.1 /records returns census_year as a year on properties and as a
January UTC timestamp in grouped results. Both represent an annual census,
with no observation time. Use the census year rather than the catalogue edit
date. Sample contains the three Docklands 2025 grouped rows and three trimmed
City commercial property records, used under CC BY 4.0.

Group by year, CLUE small area and type. Require every capacity in each sum.
For commercial addresses fetch all pages of 100 in property order (500 safety
cap), check distinct property IDs and reconcile counts and spaces to each
commercial group before filtering. The City does not promise every property
has coordinates. For example, some 2002 Docklands points are null.
