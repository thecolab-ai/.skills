# Northland Regional Council moorings

Authentication: none

[Catalogue terms](https://www.arcgis.com/home/item.html?id=186d23ac3fa0453a9722411bb0fbe4bc) are linked for attribution only.

Last verified: 2026-12-27

Read [Moorings layer 0](https://services2.arcgis.com/J8errK5dyxu7Xjf7/ArcGIS/rest/services/IRIS_Moorings__Public/FeatureServer/0)
and its public query operation. Use editingInfo.dataLastEditDate in UTC,
independent of catalogue metadata. Query by a restricted number substring
to tolerate padded identifiers. Apply a small envelope margin for projection
rounding, then compare the trimmed number and point locally. Page by ordered
OBJECTID and check the returned IDs against the complete candidate index.

The map geometry supplies coordinates. The separate text latitude and
longitude fields use inconsistent punctuation and are excluded. The query
includes IRISID as `reference` for comparison with council consent records,
plus OBJECTID, ActivitySubType, MooringNumber and MaxVesselLengthPermitted. The latter is a number with no documented
unit. The fixture retains trimmed response structure with substitute values.

An empty ID list exits 0. Exit 2 covers invalid, overbroad or locally unmatched queries, 4 blocked or rate
limited, 5 unavailable and 6 changed schema, inconsistent paging, future
edit timestamp or an entirely unusable result. Offline checks are in
`scripts/test_contract.py` and a small live query in `scripts/smoke_test.py`.

ArcGIS refused robots.txt with HTTP 403, so its crawler rules could not be verified.

A null ID list requires a separate count of zero for the same query. Inconsistent counts exit 6.
