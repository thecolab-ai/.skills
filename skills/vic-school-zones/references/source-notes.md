# Source notes

- Primary owner: Victorian Department of Education
- Primary source: https://discover.data.vic.gov.au/dataset/victorian-government-school-zones-2027
- Data licence: CC BY 4.0
- Declared outbound hosts: discover.data.vic.gov.au, content.vic.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Use the DataVic HTML page for the requested school year and follow its one
content.vic.gov.au archive link. The catalogue can be revised during the
year. Read its update date and check the archive layer list. No paging.
Lookups use the published CRS84 GeoJSON, already longitude then latitude.
The current files use closed single-ring polygons. Reject other geometries.
Prep to grade 6 uses P6. Secondary uses that grade's integrated layer and
checks the grade ranges on the three standalone layers. No inference from
school sites or road distances. Point tests use a horizontal ray. Boxes
intersect when a segment hits the box or a corner falls inside the polygon.

The fixture extracts Movelle Primary School from Primary_Integrated_2027
and selected DataVic catalogue tags. Source Victorian Department of
Education, DataVic, https://creativecommons.org/licenses/by/4.0/ .
Family enrolment enquiries only. Invalid input, past years and no match
exit 2, missing Melbourne zone data 3, blocked requests 4, network failure
5 and changed or incomplete source 6.
