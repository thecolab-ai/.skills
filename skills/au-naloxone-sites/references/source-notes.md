# Source notes

- Primary owner: Australian Government Department of Health, Disability and Ageing
- Primary source: https://services5.arcgis.com/OvOcYIrJnM97ABBA/arcgis/rest/services/Take_Home_Naloxone_Program/FeatureServer/0
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: services5.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [official map](https://experience.arcgis.com/experience/2e685f89d4e94b05b6ee5f61fff7149c)
uses web map 558161d8a4444ad397f9f9ebec695dc1. Its public layer 0 shows
Org_Name as the popup title, joins the two address lines with a comma when
both are present and shows Locality, State and Postcode. No geocoder needed.

Read layer metadata and independent record count, then fetch pages in ascending
OBJECTID order, at most ten pages of up to 2,000 records. Require matching page
lengths, transfer flags and strictly increasing IDs. Bad addresses are marked
partial. No update schedule is promised. Use dataLastEditDate in UTC, warn
after 60 days as a local freshness check.

The Department licenses the feature service under CC BY 4.0. The sample
trims it to four organisation listings with adjusted count and page size.
