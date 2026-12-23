# Source notes

- Primary owner: State of Queensland
- Primary source: https://spatial-gis.information.qld.gov.au/arcgis/rest/services/GeoscientificInformation/SoilsAndLandResource/MapServer/105
- Data licence: CC BY 4.0
- Declared outbound hosts: spatial-gis.information.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

[QSpatial record](https://qldspatial.information.qld.gov.au/catalogueadmin/rest/document?id=%7B384892C1-A3AA-44BE-B4BE-2239563A9EE3%7D)
identifies a SALI compilation. The catalogue description dates from 2023
but the live map contains later observations. No layer revision date is
assumed. The site observation field is an ArcGIS epoch millisecond value,
read as a UTC date. The future-date check uses AEST (UTC+10 year round).

The layer provides a method and value without a unit column. The
Queensland lab viewer labels sample depth ranges in metres. Percent units
were checked for specific method labels using the linked observation
records for [6A1](https://soil-chem.information.qld.gov.au/soils/ASA/933/1),
[6B1](https://soil-chem.information.qld.gov.au/soils/MAJCK/99/1),
[6B4](https://soil-chem.information.qld.gov.au/soils/ZDK/6018/1) and
[6Z](https://soil-chem.information.qld.gov.au/soils/ZCU/9040/1).
The CLI uses that mapping, without fetching a laboratory report per site.
Unverified methods keep the raw number and no unit.

Two GETs per page check count and content. Reject truncated pages, changed
fields, missing observation dates, repeated IDs and unexpected coordinates.
The fixture is a trimmed extract from layer 105, © The State of Queensland
2025, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
