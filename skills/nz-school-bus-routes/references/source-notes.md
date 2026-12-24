# Source notes

- Primary owner: Ministry of Education
- Primary source: https://services9.arcgis.com/ygJ1AFEQ1sNGJz4H/arcgis/rest/services/ST_All_Bus_Routes_Nov21Update_view/FeatureServer/42
- Data licence: See https://www.education.govt.nz/copyright and the caveat in SKILL.md.
- Declared outbound hosts: services9.arcgis.com, moenz.maps.arcgis.com (link only)
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The Ministry dashboard links web map 5db01ca2b1634a55a545efd4b8ee0fa9
and layer item 67789a0349844dd5a7f4f27a98ee7e99. Use only its public
FeatureServer table. Query count then labels in OBJECTID order without
geometry. Check the transfer flag, exact count, uniqueness of route and
direction, and that every row still represents an active Daily Bus label.
The JSON fixture trims metadata and four rows to the relevant fields.

latest_data is editingInfo.dataLastEditDate in UTC. No per-route effective
date or update cadence is assumed. The name containing Nov21Update is
a layer identifier. The observed edit time was in December 2026.

The services9.arcgis.com robots.txt request returned HTTP 403, so crawl rules are unknown.
