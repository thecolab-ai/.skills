# Source notes

- Primary owner: Australian Government Department of Health, Disability and Ageing
- Primary source: https://services5.arcgis.com/OvOcYIrJnM97ABBA/arcgis/rest/services/Declared_Public_Hospitals/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: services5.arcgis.com, www.arcgis.com, www.health.gov.au (link only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Use the Department's public ArcGIS feature layers. Private hospital layer
https://services5.arcgis.com/OvOcYIrJnM97ABBA/arcgis/rest/services/Declared_Private_Hospitals/FeatureServer/0
is dated independently. Check the public item, licence and service URL.
Use the item snippet's "as at" month for latest_data. The ArcGIS modification
date can be later. No cadence assumed. Flag possible staleness at three
calendar months behind UTC. The separate current register is a link only.

Compare the complete OBJECTID query with one attributes page. Reject extra
pages, mismatched record counts, unexpected or duplicate IDs and
schema changes. A feature lacking attributes or an integer ID counts as
skipped only when the number of such features matches the number of
unaccounted index IDs. A numeric string or float on a skipped row must
still agree with an unaccounted ID and cannot claim it twice.
HSPTL_TYP gives the declaration type.
Trim whitespace and retain postcode strings. Skip isolated incomplete rows
and mark partial. The maps use a different classification from AIHW hospital
statistics and can overlap. The December 2026 private map notes explicitly
identify Northern Beaches Hospital on both maps. The fixture trims the
publicly licensed records and matching ID sets to illustrate this case.

Health excludes search and administrative pages in robots.txt. The ArcGIS layer host returned HTTP 403 for robots.txt, so its crawler rules could not be verified.
