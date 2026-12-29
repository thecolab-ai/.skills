# Source notes

- Primary owner: City of Newcastle
- Primary source: https://services-ap1.arcgis.com/CNeUPE1voVc22gNk/arcgis/rest/services/Development_Applications_On_Notification_view/FeatureServer/0
- Data licence: Unknown (no licence specified in item metadata)
- Declared outbound hosts: services-ap1.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-26

Query the public On Exhibition layer for a count, then request only the
notification, proposal and affected land fields, without geometry.
Preserve the council's lot and plan text as one field. A missing or
unreadable optional land description is null. Reject a transfer limit,
more than 2,000 entries, count mismatch or duplicate object ID. Identify
unreadable rows by object ID or row position and mark the result partial.
Apply all user filters locally. The source describes pending applications
on notification since 2017, but even entries with an affirmative notification
flag can have past finish dates. No refresh guarantee is published.

The notification dates are UTC midnight date labels in the layer. Preserve
their calendar days. Although ArcGIS labels dates UTC, the newest `sync_date`
read 03:50 on 24 December 2026 when the layer's `editingInfo.dataLastEditDate`
was 16:50:39 UTC on 23 December (03:50:39 AEDT). Interpret the sync fields
as Australia/Sydney wall time and convert to UTC before checking age.
Skip future syncs beyond five minutes of clock tolerance and warn on feeds
with no readable sync in the last 72 hours.
The fixture retains two records' date fields, flags and structure with
replacement addresses, descriptions and file numbers.

Exit 2 means invalid input or a filter miss on a populated feed, 4 blocked or rate limited, 5 network
failure and 6 an inconsistent or incomplete feed.

ArcGIS returned HTTP 403 for robots.txt, so the map host's crawler rules could not be verified.
