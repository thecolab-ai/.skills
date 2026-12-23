# Source notes

- Primary owner: NZ Transport Agency Waka Kotahi
- Primary source: https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/SpeedLimitZoneFull__View/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: services.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [NZTA metadata](https://www.arcgis.com/sharing/rest/content/items/aa376f1f2f3643bdac4d18855229239c/info/metadata/metadata.xml?format=default&output=html)
describes certified records from 26 May 2022, nightly extraction and additional
emergency updates. It warns of bylaw migration errors. Only emergency temporary
limits are included. The ArcGIS service root robots.txt returned HTTP 403.

Layer field descriptions distinguish speedLimitZoneStartDate and
speedLimitZoneEndDate (register activity) from whenEffective and whenIneffective
(system activity). These can differ. Null dates remain null. Coverage does
not establish which lane or level a point represents.

meta.latest_data is the layer's dataLastEditDate in UTC. The CLI rejects edits
older than 48 hours or more than five minutes ahead. Retrieval is UTC.
At most three GET requests (10 seconds, 5 MB each) read the layer timestamp,
intersection object IDs and matching records. The CLI rejects over 100 IDs,
ID mismatches and transfer limits. geometry_count counts returned rows.
record_count counts distinct speedLimitZoneId values. Exit codes are 2 for
input or excessive intersections, 4 blocked or rate limited, 5 unavailable
and 6 validation failure.

The two Auckland fixture rows are trimmed from the NZTA layer, CC BY 4.0.
