# Source notes

- Primary owner: Main Roads Western Australia
- Primary source: https://catalogue.data.wa.gov.au/dataset/mrwa-road-stopping-places
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: gisservices.mainroads.wa.gov.au, catalogue.data.wa.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

[Layer 19](https://gisservices.mainroads.wa.gov.au/arcgis/rest/services/OpenData/RoadAssets_DataPortal/MapServer/19)
returns the statewide list in one ArcGIS response (1,678 of a maximum
2,000 records at verification). A transfer limit, duplicate object ID or
disagreement with the count query fails closed. Sorting and paging by
OBJECTID are local. IDs may change on refresh. The service projects points
to WGS84. Its robots.txt returned 404 from a home connection.

The [catalogue](https://catalogue.data.wa.gov.au/api/3/action/package_show?id=mrwa-road-stopping-places)
identifies the active resource and supplies last_updated_on. A date over
30 days old, checked in AWST (UTC+8 year round), triggers a warning.
This threshold is a CLI precaution. The catalogue's robots.txt returned HTML
when checked. See SKILL.md for the required attribution notice.
