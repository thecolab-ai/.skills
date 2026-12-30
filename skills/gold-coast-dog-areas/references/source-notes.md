# Gold Coast dog area polygons

- Source: https://services-ap1.arcgis.com/lnVW0dLI3fvST2hd/arcgis/rest/services/Dog_Areas/FeatureServer/0
- General rules: https://www.goldcoast.qld.gov.au/Services/Animals-pets/Dog-exercise-areas/Dog-exercise-area-map
- Authentication: none
- Last verified: 2026-12-23

Read selected attributes of every polygon without geometry. Compare the
result with the independent count before filtering locally. Reject a
transfer limit, over 2,000 records or missing section types in an otherwise
readable populated inventory. Skip malformed records and every copy of a
duplicate feature ID with named warnings. A partial inventory cannot verify
a miss. At verification there were 331
polygons. Names, map numbers and feature IDs are unsuitable as stable
park identifiers. The count is sections, not distinct parks.

Use editingInfo.dataLastEditDate in UTC as the layer date. Reject future
timestamps and warn on updates older than 60 days as a client precaution. The
layer can be republished without reviewing each restriction. The CLI
does not fetch general rules live. Check the linked map when updating
the dated summary. ArcGIS robots.txt returned HTTP 403.

The fixture selects fields from five City of Gold Coast Dog Areas records,
CC BY 4.0. Run scripts/test_contract.py offline and scripts/smoke_test.py
for a live check. Invalid or unmatched filters exit 2, blocked requests
4, network failures 5 and invalid inventories 6.

The empty count and feature fixtures are the live responses to the same
queries with `where=1=0` on 26 December 2026. Both must agree.
