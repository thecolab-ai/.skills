# Source notes

- Primary owner: Gisborne District Council
- Primary source: https://services2.arcgis.com/Z0aWguFDHESYteHT/arcgis/rest/services/GDC_RemediationTrackerBridges_Master_26092024_PublicView/FeatureServer/0
- Data licence: © Gisborne District Council. Non-commercial personal or internal business use only. https://www.gdc.govt.nz/terms-and-conditions
- Declared outbound hosts: services2.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The council embeds [this experience](https://experience.arcgis.com/experience/98d7afbb91674614a9ffeb106dacaa48).
Its [web map](https://www.arcgis.com/home/item.html?id=a44ebf99cc704b129fd8ac29d371de7f)
uses Bridge Remediation Progress. The pop-up shows phase_category as status
and phase as phase category. Preserve both fields. Its Quarter Display
expression groups estimated dates by calendar quarter. Use New Zealand
time. Source dates before 2000 (including 1900 values) are treated as
unreliable for this modern programme. The 30-day warning on the latest
record edit is a precaution. No regular update interval is promised.

Two read-only GETs request the object IDs and a single WGS84 point set
with explicit fields. Reject redirects, transfer limits, count mismatches,
duplicate or unexpected IDs before filtering. The index identifies any
unreadable records excluded from results. Ignore attachments and editor identities. The fixture retains
three public project points. The host refused robots.txt with HTTP 403
during verification. The public feature queries worked without credentials.

A verified empty layer or no local matches in a complete layer exits 0.
If any row was skipped and no match remains, the selection cannot be
verified and exits 6. Exit 2 means invalid input, 4 blocked or rate limited,
5 network failure and 6 changed, incomplete or missing map data. No result determines
whether a particular road is passable.

A null ID list requires a separate count of zero for the same query. Inconsistent counts exit 6.
