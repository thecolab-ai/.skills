# Source notes

- Primary owner: Brisbane City Council
- Primary source: https://services2.arcgis.com/dEKgZETqwmDAh1rP/arcgis/rest/services/Flood_overlay_Brisbane_River_flood_planning_area/FeatureServer/0
- Data licence: CC BY 4.0
- Declared outbound hosts: services2.arcgis.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Council's Brisbane Open Data catalogue points to the three ArcGIS Hub
items linked in SKILL.md. Query their public FeatureServer layer 0.
The items permit reuse under CC BY 4.0 and note mapping delays and
possible differences from cadastral information. ArcGIS robots.txt
returned HTTP 403 when checked.

Use editingInfo.dataLastEditDate in epoch milliseconds, independent of
catalogue metadata edits. The linked City Plan items give map references
OM-006.1 (river), OM-006.2 (creek/waterway) and OM-006.3 (overland flow).
Stay within one page, capped at 2,000 attribute rows or 50 polygons with
geometry. Check the ID index before reporting categories. Unreadable
polygons are listed by outstanding ID and excluded from category counts.
A verified zero exits 0. Invalid input exits 2, blocked access 4, connection
faults 5 and schema failures 6. Redirects, transfer limits, count conflicts,
duplicate or unexpected IDs and wholly unreadable selections fail.

The creek fixture is one real Council polygon (OBJECTID 14598), selected
attributes and WGS84 coordinates only. Run scripts/test_contract.py offline
and scripts/smoke_test.py for a live Brisbane River intersection.
