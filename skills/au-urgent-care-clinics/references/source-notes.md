# Source notes

- Primary owner: Department of Health, Disability and Ageing
- Primary source: https://www.health.gov.au/find-a-medicare-ucc
- Data licence: CC BY 4.0 for clinic dataset
- Declared outbound hosts: www.health.gov.au, services5.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The public finder uses the Medicare_Urgent_Care_Clinics ArcGIS layer, ID 0.
Query the layer metadata, complete ID index and all WGS84 points with public
GET requests. Reject transfer limits, short pages, duplicates or unexpected IDs.
Report unreadable features by their remaining index IDs. Practice is a
separate nullable field and can differ from Clinic_Name. The service
returned 137 features at verification. Data edit time is editingInfo.dataLastEditDate
(milliseconds since the Unix epoch). There is no published per-clinic check
date or guaranteed update schedule.

Fixture — three records and corresponding metadata from the Department of
Health, Disability and Ageing, Medicare Urgent Care Clinics, CC BY 4.0,
trimmed for tests. The location services and map tiles are unnecessary.

Health excludes search and administrative pages in robots.txt. The ArcGIS layer host returned HTTP 403 for robots.txt, so its crawler rules could not be verified.
