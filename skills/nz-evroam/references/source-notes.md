# Source notes

- Primary owner: NZ Transport Agency Waka Kotahi
- Primary source: https://services.arcgis.com/CXBb7LAjgIIdcsPt/arcgis/rest/services/EV_Roam_charging_stations/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: services.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The NZTA open data item describes operator-supplied records and a grouped
connectorsList format. This skill reads its public ArcGIS view, without
calling the registration-based EVRoam API. The service root robots.txt
returned 403 during verification. The data endpoint is publicly readable.

The layer's editingInfo.dataLastEditDate in epoch milliseconds becomes
meta.latest_data in UTC. Refuse layer edits older than 24 hours or more
than five minutes ahead of retrieval. Those are CLI safeguards. The item
does not guarantee an update interval or nationwide completeness.

Three GETs (10 seconds, 2 MB each) read the layer timestamp, object IDs
and attributes. The layer had 640 rows at verification, below its 2,000
record limit. A transfer limit, mismatched IDs or connector totals, invalid
flags, unrecognised status or stale snapshot fails validation. Exit codes
are 2 for input, 4 blocked or rate limited, 5 unavailable and 6 invalid data.
Coordinates use the source's longitude and latitude fields.

The fixture contains two trimmed station records from the linked NZTA
EVRoam layer, CC BY 4.0. Their historical values are only parser examples.
